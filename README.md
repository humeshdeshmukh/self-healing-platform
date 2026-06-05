# Aegis 🛡️ | Kubernetes Self-Healing Infrastructure Platform

![Kubernetes](https://img.shields.io/badge/Kubernetes-326CE5?style=for-the-badge&logo=kubernetes&logoColor=white)
![Prometheus](https://img.shields.io/badge/Prometheus-E6522C?style=for-the-badge&logo=prometheus&logoColor=white)
![Ansible](https://img.shields.io/badge/Ansible-EE0000?style=for-the-badge&logo=ansible&logoColor=white)
![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-000000?style=for-the-badge&logo=flask&logoColor=white)

Aegis is a production-grade, closed-loop **Self-Healing Infrastructure Platform** built on Kubernetes. It bridges the gap between observability and automated incident response (SRE) by detecting infrastructure and application failures in real-time and orchestrating automated recovery procedures using **Prometheus, Alertmanager, Python, and Ansible**.

---

## 🏗️ Architecture & Workflow

Aegis implements a complete event-driven self-healing loop:

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant App as Target App (faulty-app)
    participant Prom as Prometheus Operator
    participant AM as Alertmanager
    participant Aegis as Aegis Web Controller (Flask)
    participant Ans as Ansible Executor

    User->>App: 1. Inject Fault (e.g., Crash, CPU Load, Disk Fill)
    App-->>Prom: 2. Metrics Expose Fault State
    Note over Prom: 3. Alert Rule Evaluates & Fires
    Prom->>AM: 4. Dispatch Alert Payload
    AM->>Aegis: 5. Webhook Callback (/webhook)
    Note over Aegis: 6. Parse Metadata & Match Playbook
    Aegis->>Ans: 7. Spawn Asynchronous Playbook Thread
    Ans->>App: 8. Execute Kubectl/API Remediation Actions
    Ans-->>App: 9. Query status & verify recovery
    Aegis-->>User: 10. Stream Logs & Status to UI Dashboard
```

1. **Detection**: Custom Prometheus alerting rules track target application performance metrics (CPU, disk space, liveness) at highly responsive intervals.
2. **Alerting**: When a failure threshold is breached, Prometheus alerts fire and are routed by Alertmanager to Aegis's webhook callback URL.
3. **Orchestration**: The Aegis Web Controller (Python/Flask) receives the alert, parses its metadata, and runs an asynchronous background thread executing a dedicated Ansible playbook.
4. **Remediation**: The Ansible playbook runs a target task (e.g., executing container purges, spawning cleaner pods, or adjusting replicas) and verifies application recovery status, updating the user dashboard in real-time.

---

## 🛠️ Key Features & Automated Scenarios

Aegis handles four complex real-world application failure scenarios out of the box:

### 1. Pod CrashLoop Recovery
* **Problem**: The application enters a `CrashLoopBackOff` state due to a corrupted persistent state file (`/tmp/state/corrupt-state.lock`) which cannot be resolved by simple container restarts.
* **Alert Trigger**: `PodCrashLooping`
  * *Expression*: `(kube_pod_container_status_waiting_reason{reason="CrashLoopBackOff", container="faulty-app"} == 1) or (up{job="faulty-app-monitor"} == 0)`
* **Remediation Playbook**: [restart-pod.yaml](file:///my%20devops%20projects/04-self-healing-platform/ansible/restart-pod.yaml)
* **SRE Fix**: 
  1. Spawns a temporary recovery container (`alpine`) mounted to the shared HostPath volume (`/tmp/faulty-app-state`).
  2. Purges the corrupted state file (`corrupt-state.lock`).
  3. Force-deletes the crashing pod to trigger immediate replica recreation by the ReplicaSet.
  4. Waits for the deployment to return to a fully available state.

### 2. Traffic Saturation Autoscaling
* **Problem**: The target application experiences a CPU usage spike above 80% due to simulated high traffic load.
* **Alert Trigger**: `DeploymentHighCPU`
  * *Expression*: `app_cpu_usage_percent > 80`
* **Remediation Playbook**: [scale-deployment.yaml](file:///my%20devops%20projects/04-self-healing-platform/ansible/scale-deployment.yaml)
* **SRE Fix**:
  1. Detects current replica levels.
  2. Dynamically scales the deployment replicas from 1 to 3 to distribute incoming traffic load.
  3. Waits for the rolling update to complete and verifies pod availability.

### 3. Log Exhaustion Remediation
* **Problem**: Disk storage fills up due to temporary logs or large dump files in the shared storage directory.
* **Alert Trigger**: `DiskSpaceCritical`
  * *Expression*: `app_disk_usage_bytes > 40000000` (exceeding 40MB)
* **Remediation Playbook**: [clean-disk.yaml](file:///my%20devops%20projects/04-self-healing-platform/ansible/clean-disk.yaml)
* **SRE Fix**:
  1. Connects directly to the active container via `kubectl exec`.
  2. Purges the large dummy file (`large-dummy-file.tmp`).
  3. Queries the application API status to verify disk reclamation.

### 4. Service High Error Rate Recovery
* **Problem**: The application experiences a bug causing it to return HTTP 500 error responses to clients.
* **Alert Trigger**: `ServiceHighErrorRate`
  * *Expression*: `app_error_injection_active == 1`
* **Remediation Playbook**: [restart-pod.yaml](file:///my%20devops%20projects/04-self-healing-platform/ansible/restart-pod.yaml) (with `clear_fault_api=True`)
* **SRE Fix**:
  1. Calls the target application API `/clear-fault` to clear the fault state.
  2. Performs a graceful `rollout restart` of the deployment to ensure fresh container instances are running.
  3. Verifies that the service returns to a healthy status.

---

## 📂 Project Structure

```text
04-self-healing-platform/
├── README.md                  # Project Documentation
├── start.sh                   # Deployment & setup script
├── stop.sh                    # Teardown & cleanup script
├── .gitignore                 # Git ignore file for development
├── app/
│   ├── app.py                 # Flask server (Dashboard & Webhook receiver)
│   ├── Dockerfile             # Controller Dockerfile (contains Ansible & kubectl)
│   ├── static/
│   │   ├── style.css          # Premium Dark Mode Glassmorphic CSS styling
│   │   └── script.js          # Live dashboard updates & action handlers
│   └── templates/
│       └── index.html         # Web Dashboard markup
├── faulty-app/
│   ├── app.py                 # Target app with fault-injection endpoints & custom metrics
│   └── Dockerfile             # Target app Dockerfile
├── ansible/
│   ├── restart-pod.yaml       # Playbook: recovers crashlooping pods
│   ├── scale-deployment.yaml  # Playbook: scales deployments
│   └── clean-disk.yaml        # Playbook: purges container logs/temp files
└── kubernetes/
    ├── faulty-app-deployment.yaml   # Target deployment, service & ServiceMonitor
    ├── self-healing-rbac.yaml        # ServiceAccount & ClusterRole permissions
    ├── self-healing-deployment.yaml  # Controller deployment & NodePort service
    ├── prometheus-rules.yaml         # Custom PrometheusRule definitions
    └── prometheus-values.yaml        # Helm config for Alertmanager webhook routing
```

---

## 🚀 Getting Started

### Prerequisites
* **Kubernetes (Minikube)**: A running local cluster.
* **Helm v3**: For installing the Prometheus Operator stack.
* **Docker CLI**: For building local container images.

### Quick Start
To build the Docker images, spin up the Prometheus monitoring stack, deploy Aegis, and run the self-healing platform:

```bash
# Make scripts executable
chmod +x start.sh stop.sh

# Run setup and deploy
./start.sh
```

### Accessing the Aegis Dashboard
Once the startup script completes, you can access the UI directly in your browser:
```text
http://<MINIKUBE_IP>:30500
```
*(If the NodePort is blocked, run: `kubectl port-forward svc/self-healing-controller 5000:5000 -n observability` and go to `http://localhost:5000`)*

### 🔍 Diagnostic Tools
- **Prometheus Server Console**:
  ```bash
  kubectl port-forward svc/prometheus-operator-kube-p-prometheus 9090:9090 -n observability
  ```
- **Alertmanager UI**:
  ```bash
  kubectl port-forward svc/prometheus-operator-kube-p-alertmanager 9093:9093 -n observability
  ```

### Tearing Down the Platform
To cleanly wipe out all created namespaces, Helm releases, deployments, and state directories:
```bash
./stop.sh
```

---

## 🧪 Interactive Fault Injection Guide

You can trigger incident alerts and verify the self-healing remediation in real-time either via the **Aegis Web UI Dashboard** or using the command-line **`curl`** commands below.

### 1. Trigger Pod CrashLoop (Crash Fault)
Writes a crash lockfile and terminates the process, forcing the container to crash on startup:
```bash
curl -X POST http://<MINIKUBE_IP>:30500/api/inject-fault -H "Content-Type: application/json" -d '{"type": "crash"}'
```
* **Expected Result**: Pod goes into `CrashLoopBackOff`. The dashboard detects the event, triggers `restart-pod.yaml`, spins up a recovery container, cleans the lockfile, and restarts the pod to a healthy status.

### 2. Trigger CPU Saturation (Traffic load)
Generates high CPU load simulating heavy traffic:
```bash
curl -X POST http://<MINIKUBE_IP>:30500/api/inject-fault -H "Content-Type: application/json" -d '{"type": "cpu"}'
```
* **Expected Result**: CPU usage jumps to 95%. Prometheus fires the `DeploymentHighCPU` alert after 5 seconds, triggering `scale-deployment.yaml` which scales replicas to 3.

### 3. Trigger Disk Exhaustion (Storage Fill)
Fills the `/tmp/state` directory with a 50MB dummy file:
```bash
curl -X POST http://<MINIKUBE_IP>:30500/api/inject-fault -H "Content-Type: application/json" -d '{"type": "disk"}'
```
* **Expected Result**: Custom gauge reports > 50MB. Prometheus fires `DiskSpaceCritical`. Aegis triggers `clean-disk.yaml` to run `kubectl exec` and purge the file, restoring disk space.

### 4. Trigger High HTTP 500 Error Rates (Service Bug)
Configures the app to return HTTP 500 for all client requests:
```bash
curl -X POST http://<MINIKUBE_IP>:30500/api/inject-fault -H "Content-Type: application/json" -d '{"type": "error"}'
```
* **Expected Result**: Service returns 500s. Prometheus fires `ServiceHighErrorRate`. Aegis executes `restart-pod.yaml` with the `clear_fault_api` flag to clear the bug and rollout-restart the pods gracefully.

---

## 🛡️ Technologies Used
* **Container Orchestration**: Kubernetes (Pods, Deployments, Services, RBAC, ServiceMonitors, PrometheusRules)
* **Monitoring & Alerting**: Prometheus Core, Alertmanager (v2)
* **Configuration Management & Remediation**: Ansible (Local connection execution, task validation, kubectl automation)
* **Development Backend**: Python 3.11, Flask
* **Frontend Design**: HTML5, CSS3 Custom Properties (Glassmorphic Dark Mode), JS (Fetch API, Live Polling)
* **Local Env**: Minikube, Helm v3, Docker CLI
