import os
import sys
import time
import threading
import shutil
from flask import Flask, jsonify, request
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST, Counter, Gauge, CollectorRegistry

# Check for corrupt state on startup
STATE_DIR = "/tmp/state"
LOCK_FILE = os.path.join(STATE_DIR, "corrupt-state.lock")

if os.path.exists(LOCK_FILE):
    print("CRITICAL: Corrupt state file found at startup! Crashing immediately...", file=sys.stderr)
    sys.exit(1)

app = Flask(__name__)

# Prometheus Metrics Setup
registry = CollectorRegistry()
http_requests_total = Counter(
    "http_requests_total", 
    "Total HTTP requests", 
    ["method", "endpoint", "status"],
    registry=registry
)
cpu_usage_gauge = Gauge(
    "app_cpu_usage_percent", 
    "Simulated CPU usage percentage",
    registry=registry
)
disk_usage_gauge = Gauge(
    "app_disk_usage_bytes", 
    "Disk space used in the state directory in bytes",
    registry=registry
)
error_injection_status = Gauge(
    "app_error_injection_active",
    "Status of error injection (1 = active, 0 = inactive)",
    registry=registry
)

# App State
has_errors = False
cpu_spinning = False

def track_disk_usage():
    while True:
        try:
            if os.path.exists(STATE_DIR):
                total, used, free = shutil.disk_usage(STATE_DIR)
                # If dummy file exists, let's report it, or just calculate directory size
                dir_size = 0
                for path, dirs, files in os.walk(STATE_DIR):
                    for f in files:
                        fp = os.path.join(path, f)
                        dir_size += os.path.getsize(fp)
                disk_usage_gauge.set(dir_size)
            else:
                disk_usage_gauge.set(0)
        except Exception as e:
            print(f"Error tracking disk: {e}", file=sys.stderr)
        time.sleep(5)

# Start disk tracking thread
threading.Thread(target=track_disk_usage, daemon=True).start()

def spin_cpu(duration):
    global cpu_spinning
    cpu_spinning = True
    cpu_usage_gauge.set(95.0)
    end_time = time.time() + duration
    while time.time() < end_time and cpu_spinning:
        # Spin CPU
        _ = 12345 * 67890
    cpu_spinning = False
    cpu_usage_gauge.set(5.0)

@app.before_request
def before_request():
    # If error injection is active, return 500 for non-fault endpoints
    global has_errors
    if has_errors and request.path not in ["/clear-fault", "/metrics", "/health", "/status"]:
        http_requests_total.labels(method=request.method, endpoint=request.path, status="500").inc()
        return jsonify({"status": "error", "message": "Internal Server Error (Injected)"}), 500

@app.after_request
def after_request(response):
    if response.status_code != 500 or request.path in ["/clear-fault", "/metrics", "/health", "/status"]:
        http_requests_total.labels(method=request.method, endpoint=request.path, status=str(response.status_code)).inc()
    return response

@app.route("/")
def home():
    return jsonify({
        "status": "healthy",
        "message": "Welcome to the Self-Healing Target App",
        "endpoints": {
            "/status": "Get current app status metrics",
            "/health": "Liveness/Readiness probe endpoint",
            "/crash": "Trigger pod crash (writes lock file and exits)",
            "/cpu-load?seconds=X": "Generate CPU load for X seconds",
            "/disk-fill": "Fill disk space with dummy file",
            "/error?enable=true|false": "Toggle HTTP 500 error mode",
            "/clear-fault": "Manually clear all faults"
        }
    })

@app.route("/status")
def status():
    dummy_file = os.path.join(STATE_DIR, "large-dummy-file.tmp")
    disk_filled = os.path.exists(dummy_file)
    return jsonify({
        "pod_name": os.getenv("POD_NAME", "unknown-pod"),
        "node_name": os.getenv("NODE_NAME", "unknown-node"),
        "crash_lock_exists": os.path.exists(LOCK_FILE),
        "cpu_spinning": cpu_spinning,
        "disk_filled": disk_filled,
        "error_injection_active": has_errors
    })

@app.route("/health")
def health():
    if os.path.exists(LOCK_FILE):
        return "Unhealthy (Lockfile exists)", 500
    return "Healthy", 200

@app.route("/crash")
def crash():
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(LOCK_FILE, "w") as f:
        f.write(f"Crashed at {time.time()}")
    
    def shutdown():
        time.sleep(1)
        print("Crash endpoint triggered. Exiting container...", file=sys.stderr)
        os._exit(1)
        
    threading.Thread(target=shutdown).start()
    return jsonify({"status": "crashing", "message": "Crash lockfile written. Pod will exit in 1 second."})

@app.route("/cpu-load")
def cpu_load():
    seconds = int(request.args.get("seconds", 30))
    if cpu_spinning:
        return jsonify({"status": "busy", "message": "CPU load generation already running."})
    
    threading.Thread(target=spin_cpu, args=(seconds,)).start()
    return jsonify({"status": "triggered", "message": f"Generating CPU load for {seconds} seconds."})

@app.route("/disk-fill")
def disk_fill():
    os.makedirs(STATE_DIR, exist_ok=True)
    dummy_file = os.path.join(STATE_DIR, "large-dummy-file.tmp")
    
    # Write a 50MB dummy file
    with open(dummy_file, "wb") as f:
        f.write(os.urandom(50 * 1024 * 1024))
        
    return jsonify({"status": "filled", "message": "Wrote 50MB dummy file to simulate disk fill."})

@app.route("/error")
def toggle_error():
    global has_errors
    enable = request.args.get("enable", "true").lower() == "true"
    has_errors = enable
    error_injection_status.set(1 if has_errors else 0)
    return jsonify({"status": "success", "message": f"HTTP 500 error injection set to {has_errors}"})

@app.route("/clear-fault")
def clear_fault():
    global has_errors, cpu_spinning
    has_errors = False
    cpu_spinning = False
    error_injection_status.set(0)
    cpu_usage_gauge.set(5.0)
    
    # Clean files
    if os.path.exists(LOCK_FILE):
        os.remove(LOCK_FILE)
    dummy_file = os.path.join(STATE_DIR, "large-dummy-file.tmp")
    if os.path.exists(dummy_file):
        os.remove(dummy_file)
        
    return jsonify({"status": "cleared", "message": "All faults cleared successfully."})

@app.route("/metrics")
def metrics():
    return generate_latest(registry), 200, {"Content-Type": CONTENT_TYPE_LATEST}

if __name__ == "__main__":
    os.makedirs(STATE_DIR, exist_ok=True)
    app.run(host="0.0.0.0", port=8080)
