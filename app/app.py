import os
import json
import uuid
import time
import subprocess
import threading
import requests
from flask import Flask, render_template, jsonify, request

app = Flask(__name__)

# Global In-Memory Stores
alert_events = []
remediation_jobs = {}
job_outputs = {}

# Target application service info
TARGET_SERVICE_URL = "http://faulty-app-service.default.svc.cluster.local"

def run_playbook(job_id, playbook_path, extra_vars):
    remediation_jobs[job_id]["status"] = "Running"
    job_outputs[job_id] = f"--- STARTING PLAYBOOK {playbook_path} ---\n"
    job_outputs[job_id] += f"Time: {time.strftime('%Y-%m-%d %H:%M:%S')}\n"
    job_outputs[job_id] += f"Variables: {json.dumps(extra_vars, indent=2)}\n\n"
    
    # Construct Ansible command
    # Run with connection local since the playbook will use kubectl internally
    cmd = ["ansible-playbook", playbook_path]
    if extra_vars:
        cmd.extend(["--extra-vars", json.dumps(extra_vars)])
        
    try:
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1
        )
        
        for line in process.stdout:
            job_outputs[job_id] += line
            
        process.wait()
        
        if process.returncode == 0:
            remediation_jobs[job_id]["status"] = "Success"
            job_outputs[job_id] += "\n--- PLAYBOOK COMPLETED SUCCESSFULLY ---"
        else:
            remediation_jobs[job_id]["status"] = "Failed"
            job_outputs[job_id] += f"\n--- PLAYBOOK FAILED WITH EXIT CODE {process.returncode} ---"
            
    except Exception as e:
        remediation_jobs[job_id]["status"] = "Failed"
        job_outputs[job_id] += f"\nException occurred during execution: {str(e)}"

def trigger_remediation(alert_name, labels):
    job_id = str(uuid.uuid4())
    playbook_path = None
    extra_vars = {}
    
    if alert_name == "PodCrashLooping":
        playbook_path = "/app/ansible/restart-pod.yaml"
        extra_vars = {
            "pod_name": labels.get("pod", ""),
            "namespace": labels.get("namespace", "default")
        }
    elif alert_name == "DeploymentHighCPU":
        playbook_path = "/app/ansible/scale-deployment.yaml"
        extra_vars = {
            "deployment_name": "faulty-app",
            "namespace": labels.get("namespace", "default"),
            "replicas": 3
        }
    elif alert_name == "DiskSpaceCritical":
        playbook_path = "/app/ansible/clean-disk.yaml"
        extra_vars = {
            "pod_name": labels.get("pod", ""),
            "namespace": labels.get("namespace", "default")
        }
    elif alert_name == "ServiceHighErrorRate":
        # Resolve error rate by triggering api fix and restarting deployment
        playbook_path = "/app/ansible/restart-pod.yaml"
        extra_vars = {
            "pod_name": labels.get("pod", ""),
            "namespace": labels.get("namespace", "default"),
            "clear_fault_api": True
        }
        
    if playbook_path:
        remediation_jobs[job_id] = {
            "id": job_id,
            "alert_name": alert_name,
            "playbook": os.path.basename(playbook_path),
            "status": "Pending",
            "timestamp": time.strftime('%Y-%m-%d %H:%M:%S')
        }
        
        thread = threading.Thread(
            target=run_playbook,
            args=(job_id, playbook_path, extra_vars),
            daemon=True
        )
        thread.start()
        return job_id
    return None

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/webhook", methods=["POST"])
def webhook():
    try:
        data = request.get_json()
        print(f"Received Alertmanager Webhook: {json.dumps(data)}")
        
        # Alertmanager sends payload with a list of alerts
        alerts = data.get("alerts", [])
        for alert in alerts:
            alert_name = alert.get("labels", {}).get("alertname", "UnknownAlert")
            status = alert.get("status", "firing")
            labels = alert.get("labels", {})
            annotations = alert.get("annotations", {})
            summary = annotations.get("summary", "No summary provided")
            
            event = {
                "id": str(uuid.uuid4()),
                "alertname": alert_name,
                "status": status,
                "labels": labels,
                "summary": summary,
                "timestamp": time.strftime('%Y-%m-%d %H:%M:%S')
            }
            alert_events.append(event)
            
            # Auto-remediate only if alert is firing
            if status == "firing":
                job_id = trigger_remediation(alert_name, labels)
                if job_id:
                    event["remediation_job_id"] = job_id
                    print(f"Triggered remediation job {job_id} for alert {alert_name}")
                    
        return jsonify({"status": "received"}), 200
    except Exception as e:
        print(f"Error handling webhook: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/dashboard-state", methods=["GET"])
def dashboard_state():
    # Fetch Pods in Default Namespace
    pods = []
    app_status = {
        "replicas": 0,
        "running_replicas": 0,
        "cpu_load": "Unknown",
        "disk_usage": "Unknown",
        "errors_active": "Unknown",
        "has_corrupt_state": False
    }
    
    try:
        # Get pods from Kubectl CLI
        result = subprocess.run(
            ["kubectl", "get", "pods", "-n", "default", "-l", "app=faulty-app", "-o", "json"],
            capture_output=True, text=True, check=True
        )
        data = json.loads(result.stdout)
        
        for item in data.get("items", []):
            name = item["metadata"]["name"]
            status_phase = item["status"]["phase"]
            
            # Check containers status for CrashLoopBackOff etc.
            container_statuses = item["status"].get("containerStatuses", [])
            state_str = status_phase
            restarts = 0
            if container_statuses:
                restarts = container_statuses[0].get("restartCount", 0)
                state = container_statuses[0].get("state", {})
                if "waiting" in state:
                    state_str = state["waiting"].get("reason", "Waiting")
                elif "terminated" in state:
                    state_str = state["terminated"].get("reason", "Terminated")
                elif "running" in state:
                    state_str = "Running"
                    
            pods.append({
                "name": name,
                "status": state_str,
                "restarts": restarts,
                "ip": item["status"].get("podIP", "N/A"),
                "node": item["spec"].get("nodeName", "N/A"),
                "created": item["metadata"]["creationTimestamp"]
            })
            
            app_status["replicas"] += 1
            if state_str == "Running":
                app_status["running_replicas"] += 1
                
    except Exception as e:
        print(f"Error listing pods: {e}")
        pods = []

    # Try to query Target App `/status` endpoint directly for details
    try:
        resp = requests.get(f"{TARGET_SERVICE_URL}/status", timeout=2)
        if resp.status_code == 200:
            status_data = resp.json()
            app_status["cpu_load"] = "High (95%)" if status_data.get("cpu_spinning") else "Normal (~5%)"
            app_status["errors_active"] = "Enabled (HTTP 500)" if status_data.get("error_injection_active") else "Disabled"
            app_status["has_corrupt_state"] = status_data.get("crash_lock_exists")
            
            # Fetch metrics for disk usage
            metrics_resp = requests.get(f"{TARGET_SERVICE_URL}/metrics", timeout=2)
            if metrics_resp.status_code == 200:
                for line in metrics_resp.text.split("\n"):
                    if line.startswith("app_disk_usage_bytes"):
                        bytes_used = float(line.split()[1])
                        app_status["disk_usage"] = f"{bytes_used / (1024 * 1024):.2f} MB"
                        break
    except Exception as e:
        # App might be down
        app_status["cpu_load"] = "Unreachable"
        app_status["disk_usage"] = "Unreachable"
        app_status["errors_active"] = "Unreachable"
        if len(pods) > 0 and any(p["status"] in ["CrashLoopBackOff", "Error"] for p in pods):
            app_status["has_corrupt_state"] = True

    return jsonify({
        "pods": pods,
        "app_status": app_status,
        "alerts": alert_events[-15:], # last 15 alerts
        "remediations": list(remediation_jobs.values())[-10:] # last 10 jobs
    })

@app.route("/api/job-output/<job_id>", methods=["GET"])
def job_output(job_id):
    output = job_outputs.get(job_id, "Job output not found.")
    return jsonify({
        "job_id": job_id,
        "output": output
    })

@app.route("/api/inject-fault", methods=["POST"])
def inject_fault():
    fault_type = request.json.get("type")
    try:
        if fault_type == "crash":
            # Call /crash on faulty app
            resp = requests.get(f"{TARGET_SERVICE_URL}/crash", timeout=2)
            return jsonify(resp.json())
        elif fault_type == "cpu":
            # Call /cpu-load
            resp = requests.get(f"{TARGET_SERVICE_URL}/cpu-load?seconds=90", timeout=2)
            return jsonify(resp.json())
        elif fault_type == "disk":
            # Call /disk-fill
            resp = requests.get(f"{TARGET_SERVICE_URL}/disk-fill", timeout=2)
            return jsonify(resp.json())
        elif fault_type == "error":
            # Toggle error
            resp = requests.get(f"{TARGET_SERVICE_URL}/error?enable=true", timeout=2)
            return jsonify(resp.json())
        else:
            return jsonify({"status": "error", "message": "Unknown fault type"}), 400
    except Exception as e:
        return jsonify({"status": "error", "message": f"Could not contact target app: {str(e)}"}), 500

@app.route("/api/manual-heal", methods=["POST"])
def manual_heal():
    action = request.json.get("action")
    labels = {"namespace": "default", "pod": ""}
    
    # Fetch first pod name if needed
    try:
        result = subprocess.run(
            ["kubectl", "get", "pods", "-n", "default", "-l", "app=faulty-app", "-o", "jsonpath={.items[0].metadata.name}"],
            capture_output=True, text=True
        )
        labels["pod"] = result.stdout.strip()
    except:
        pass
        
    job_id = None
    if action == "restart":
        job_id = trigger_remediation("PodCrashLooping", labels)
    elif action == "scale":
        job_id = trigger_remediation("DeploymentHighCPU", labels)
    elif action == "clean":
        job_id = trigger_remediation("DiskSpaceCritical", labels)
    elif action == "clear_faults":
        try:
            # Directly call clear fault api
            resp = requests.get(f"{TARGET_SERVICE_URL}/clear-fault", timeout=2)
            return jsonify({"status": "success", "message": "Clear faults API triggered", "details": resp.json()})
        except Exception as e:
            return jsonify({"status": "error", "message": f"Failed to clear faults: {e}"})
            
    if job_id:
        return jsonify({"status": "success", "job_id": job_id})
    return jsonify({"status": "error", "message": "Invalid action or could not trigger job"}), 400

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
