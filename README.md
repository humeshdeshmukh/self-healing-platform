# Aegis | Self-Healing Infrastructure Platform

Aegis is a production-grade **Self-Healing Infrastructure Platform** built on Kubernetes. It bridges the gap between observability and automated incident response (SRE) by detecting infrastructure and application failures in real-time and orchestrating closed-loop recovery procedures using **Prometheus, Alertmanager, Python, and Ansible**.

## Architecture & Workflow

```text
 Pod Crash / Saturation
          │
          ▼
   Prometheus Scraper  ──[Custom Rule Match]──► Prometheus Alerting Engine
                                                       │
                                                       ▼
                                                 Alertmanager
                                                       │
                                              [Webhook Callback]
                                                       │
                                                       ▼
   Target Application  ◄──[Remediates Pods]──  Self-Healing Web Controller
      (faulty-app)                               (Flask / Ansible)
```

1. **Detection**: Custom Prometheus alerting rules track target application performance metrics (CPU, disk space, liveness) at highly responsive intervals.
2. **Alerting**: When a failure threshold is breached, Prometheus alerts fire and are grouped by Alertmanager, which dispatches a webhook callback payload.
3. **Orchestration**: The Aegis Web Controller (Python/Flask) receives the alert, parses its metadata, and runs an asynchronous background thread executing a dedicated Ansible playbook.
4. **Remediation**: The Ansible playbook runs a target task (e.g., executing container purges, spawning cleaner pods, or adjusting replicas) and verifies application recovery status, updating the user dashboard in real-time.

---

## Key Features & Automated Scenarios

### 1. Pod CrashLoop Recovery (Auto Restart)
* **Problem**: Application enters a `CrashLoopBackOff` state due to a corrupted persistent state file (`/tmp/state/corrupt-state.lock`) which cannot be resolved by simple container restarts.
* **Alert Trigger**: `PodCrashLooping` (based on Pod Status reason or targets going down).
* **Remediation Playbook**: `restart-pod.yaml`
* **SRE Fix**: Spawns a temporary recovery container mounted to the shared HostPath volume, purges the corrupted state file, deletes the crashing pod, and verifies that the ReplicaSet successfully restarts a healthy pod.

### 2. Traffic Saturation Autoscaling (Auto Scaling)
* **Problem**: Target application experiences a CPU usage spike above 80%.
* **Alert Trigger**: `DeploymentHighCPU` (based on Custom Prometheus metric `app_cpu_usage_percent`).
* **Remediation Playbook**: `scale-deployment.yaml`
* **SRE Fix**: Dynamically scales the deployment replicas from 1 to 3 to distribute incoming load, waiting for rollout completion.

### 3. Log Exhaustion Remediation (Auto Remediation)
* **Problem**: Storage fills up due to temporary logs or large dump files.
* **Alert Trigger**: `DiskSpaceCritical` (based on custom metric `app_disk_usage_bytes` > 40MB).
* **Remediation Playbook**: `clean-disk.yaml`
* **SRE Fix**: Connects directly to the container via `kubectl exec`, deletes the temporary dummy file, and queries the application API to verify disk reclamation.

---

## Project Structure

```text
04-self-healing-platform/
├── README.md                  # Project Documentation
├── start.sh                   # Deployment & setup script
├── stop.sh                    # Teardown & cleanup script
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

## Getting Started

### Prerequisites
* **Kubernetes (Minikube)**: A running cluster.
* **Helm**: For deploying the Prometheus Operator.
* **Docker**: Local container runtime.

### Quick Start
To build the Docker images, spin up the Prometheus monitoring stack, deploy Aegis, and run the self-healing platform:

```bash
chmod +x start.sh stop.sh
./start.sh
```

### Accessing the Aegis Dashboard
Once the startup script completes, the platform will print the dashboard URL. You can access the UI directly in your browser:
```text
http://<MINIKUBE_IP>:30500
```
*(If the NodePort is blocked, run: `kubectl port-forward svc/self-healing-controller 5000:5000 -n observability` and go to `http://localhost:5000`)*

### Tearing Down the Platform
To cleanly wipe out all created namespaces, Helm releases, deployments, and state directories:
```bash
./stop.sh
```

---

## Technologies Used
* **Container Orchestration**: Kubernetes (Pods, Deployments, Services, RBAC, ServiceMonitors, PrometheusRules)
* **Monitoring & Alerting**: Prometheus Core, Alertmanager (v2)
* **Configuration Management**: Ansible (Local connection execution, task validation)
* **Development Backend**: Python 3.11, Flask
* **Frontend Design**: HTML5, CSS3 Custom Properties (Glassmorphic Dark Mode), JS (Fetch API, Live Polling)
* **Local Env**: Minikube, Helm v3, Docker CLI
