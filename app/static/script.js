let selectedJobId = null;
let pollConsoleInterval = null;

document.addEventListener("DOMContentLoaded", () => {
    // Start dashboard polling
    pollDashboard();
    setInterval(pollDashboard, 2000);
});

// Main dashboard polling function
async function pollDashboard() {
    try {
        const response = await fetch("/api/dashboard-state");
        if (!response.ok) throw new Error("Dashboard API error");
        
        const data = await response.json();
        
        updateMetrics(data.app_status);
        updatePodsTable(data.pods);
        updateAlerts(data.alerts);
        updateJobs(data.remediations);
        
        // If a job is currently running in the console, refresh the log
        if (selectedJobId) {
            const activeJob = data.remediations.find(j => j.id === selectedJobId);
            if (activeJob) {
                updateConsoleHeader(activeJob.playbook, activeJob.status);
                // Poll output
                fetchJobOutput(selectedJobId);
            }
        }
    } catch (error) {
        console.error("Error polling dashboard:", error);
    }
}

// Update App status cards
function updateMetrics(status) {
    // Replicas
    const replicasEl = document.getElementById("val-replicas");
    replicasEl.innerText = `${status.running_replicas} / ${status.replicas}`;
    if (status.running_replicas === 0) {
        replicasEl.className = "metric-val text-danger";
    } else if (status.running_replicas < status.replicas) {
        replicasEl.className = "metric-val text-warning";
    } else {
        replicasEl.className = "metric-val text-success";
    }

    // CPU
    const cpuEl = document.getElementById("val-cpu");
    cpuEl.innerText = status.cpu_load;
    if (status.cpu_load.includes("High")) {
        cpuEl.className = "metric-val text-danger";
    } else if (status.cpu_load === "Unreachable") {
        cpuEl.className = "metric-val text-muted";
    } else {
        cpuEl.className = "metric-val text-success";
    }

    // Disk
    const diskEl = document.getElementById("val-disk");
    diskEl.innerText = status.disk_usage;
    if (status.disk_usage.includes("Unreachable")) {
        diskEl.className = "metric-val text-muted";
    } else if (parseFloat(status.disk_usage) > 40) {
        diskEl.className = "metric-val text-danger";
    } else {
        diskEl.className = "metric-val text-success";
    }

    // Errors
    const errorsEl = document.getElementById("val-errors");
    errorsEl.innerText = status.errors_active;
    if (status.errors_active.includes("Enabled")) {
        errorsEl.className = "metric-val text-danger";
    } else if (status.errors_active === "Unreachable") {
        errorsEl.className = "metric-val text-muted";
    } else {
        errorsEl.className = "metric-val text-success";
    }
}

// Update Kubernetes Pods List
function updatePodsTable(pods) {
    const tableBody = document.querySelector("#pods-table tbody");
    const podCountEl = document.getElementById("pod-count");
    
    podCountEl.innerText = `${pods.length} Pod${pods.length !== 1 ? 's' : ''}`;
    
    if (pods.length === 0) {
        tableBody.innerHTML = `<tr><td colspan="5" class="text-center text-muted">No application pods running. Check deployment status.</td></tr>`;
        return;
    }
    
    let html = "";
    pods.forEach(pod => {
        let statusClass = "status-pending-text";
        if (pod.status === "Running") {
            statusClass = "status-running-text";
        } else if (pod.status.includes("Crash") || pod.status === "Error" || pod.status === "Terminated") {
            statusClass = "status-crashloop-text";
        }
        
        const restartText = pod.restarts > 0 ? `<span class="text-warning font-weight-bold">${pod.restarts}</span>` : pod.restarts;
        
        html += `
            <tr>
                <td><i class="fa-solid fa-cube text-muted" style="margin-right: 0.5rem;"></i>${pod.name}</td>
                <td class="${statusClass}">${pod.status}</td>
                <td>${restartText}</td>
                <td>${pod.ip}</td>
                <td>${pod.node}</td>
            </tr>
        `;
    });
    tableBody.innerHTML = html;
}

// Update Alerts List
function updateAlerts(alerts) {
    const alertsContainer = document.getElementById("alerts-list");
    
    if (!alerts || alerts.length === 0) {
        alertsContainer.innerHTML = `<div class="empty-list-msg">No alerts received yet. Awaiting Prometheus scrape...</div>`;
        return;
    }
    
    // Sort alerts: Firing first, then by time desc
    const sortedAlerts = [...alerts].sort((a, b) => {
        if (a.status === "firing" && b.status !== "firing") return -1;
        if (a.status !== "firing" && b.status === "firing") return 1;
        return new Date(b.timestamp) - new Date(a.timestamp);
    });
    
    let html = "";
    sortedAlerts.forEach(alert => {
        const isFiring = alert.status === "firing";
        const statusBadgeClass = isFiring ? "status-firing" : "status-resolved";
        const iconColor = isFiring ? "text-danger" : "text-success";
        const icon = isFiring ? "fa-triangle-exclamation" : "fa-circle-check";
        
        html += `
            <div class="list-item" onclick="if('${alert.remediation_job_id || ''}') selectJob('${alert.remediation_job_id}')">
                <div class="list-item-meta">
                    <span class="list-item-title"><i class="fa-solid ${icon} ${iconColor}" style="margin-right: 0.5rem;"></i>${alert.alertname}</span>
                    <span class="list-item-desc">${alert.summary}</span>
                    <span class="list-item-time">${alert.timestamp} | Namespace: ${alert.labels.namespace || 'default'}</span>
                </div>
                <span class="status-indicator ${statusBadgeClass}">${alert.status}</span>
            </div>
        `;
    });
    
    alertsContainer.innerHTML = html;
}

// Update Remediation Jobs List
function updateJobs(jobs) {
    const jobsContainer = document.getElementById("jobs-list");
    
    if (!jobs || jobs.length === 0) {
        jobsContainer.innerHTML = `<div class="empty-list-msg">No self-healing operations triggered.</div>`;
        return;
    }
    
    // Sort jobs: latest first
    const sortedJobs = [...jobs].sort((a, b) => new Date(b.timestamp) - new Date(a.timestamp));
    
    let html = "";
    sortedJobs.forEach(job => {
        let statusClass = "status-pending";
        if (job.status === "Running") statusClass = "status-running";
        else if (job.status === "Success") statusClass = "status-success";
        else if (job.status === "Failed") statusClass = "status-failed";
        
        const isSelected = job.id === selectedJobId ? "style='background: rgba(99, 102, 241, 0.08); border-color: rgba(99, 102, 241, 0.25);'" : "";
        
        html += `
            <div class="list-item" ${isSelected} onclick="selectJob('${job.id}')">
                <div class="list-item-meta">
                    <span class="list-item-title"><i class="fa-solid fa-gears" style="margin-right: 0.5rem; color: #818cf8;"></i>${job.alert_name}</span>
                    <span class="list-item-desc">Playbook: ${job.playbook}</span>
                    <span class="list-item-time">${job.timestamp}</span>
                </div>
                <span class="status-indicator ${statusClass}">${job.status}</span>
            </div>
        `;
    });
    
    jobsContainer.innerHTML = html;
}

// Select a job to view in the console
function selectJob(jobId) {
    selectedJobId = jobId;
    
    // Smooth scroll to console
    document.getElementById("console-section").scrollIntoView({ behavior: 'smooth' });
    
    // Instantly fetch output
    fetchJobOutput(jobId);
}

// Update console metadata
function updateConsoleHeader(playbook, status) {
    document.getElementById("current-job-playbook").innerText = playbook;
    const statusEl = document.getElementById("current-job-status");
    statusEl.innerText = status;
    statusEl.className = `status-badge status-${status.toLowerCase()}`;
}

// Fetch job stdout
async function fetchJobOutput(jobId) {
    try {
        const response = await fetch(`/api/job-output/${jobId}`);
        if (!response.ok) throw new Error("Job output API error");
        
        const data = await response.json();
        const consoleOut = document.getElementById("console-output");
        
        // Only update if text has changed to prevent scrolling issues
        if (consoleOut.innerText !== data.output) {
            const shouldScroll = consoleOut.scrollHeight - consoleOut.clientHeight - consoleOut.scrollTop < 60;
            consoleOut.innerText = data.output;
            if (shouldScroll) {
                consoleOut.scrollTop = consoleOut.scrollHeight;
            }
        }
    } catch (error) {
        console.error("Error fetching job output:", error);
    }
}

// Close console panel
function closeConsole() {
    selectedJobId = null;
    document.getElementById("current-job-playbook").innerText = "Select a job to view output";
    const statusEl = document.getElementById("current-job-status");
    statusEl.innerText = "N/A";
    statusEl.className = "status-badge";
    document.getElementById("console-output").innerText = "Select a running or completed healing automation from the list to stream its Ansible playbook execution log.";
}

// Inject fault API wrapper
async function injectFault(type) {
    const confirmActions = {
        crash: "Inject a Corrupt State into the target app? This will cause the Pod to crash-loop and become unreachable.",
        cpu: "Inject a High CPU Spike? This will trigger an alert that initiates horizontal auto-scaling.",
        disk: "Fill target container disk storage to 100% capacity?",
        error: "Enable injected HTTP 500 server errors on all web handlers?"
    };
    
    if (!confirm(confirmActions[type])) return;
    
    try {
        const response = await fetch("/api/inject-fault", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ type })
        });
        
        const result = await response.json();
        alert(`Fault injected: ${result.message || result.status}`);
        pollDashboard();
    } catch (error) {
        console.error("Error injecting fault:", error);
        alert(`Error injecting fault. Server response: ${error}`);
    }
}

// Manual Heal API wrapper
async function manualHeal(action) {
    try {
        const response = await fetch("/api/manual-heal", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ action })
        });
        
        const result = await response.json();
        if (result.status === "success") {
            if (result.job_id) {
                alert("Manual recovery playbook execution started!");
                selectJob(result.job_id);
            } else {
                alert(`API Action succeeded: ${result.message}`);
            }
        } else {
            alert(`Failed to trigger manual healing: ${result.message}`);
        }
        pollDashboard();
    } catch (error) {
        console.error("Error triggering manual healing:", error);
        alert(`Network error during action: ${error}`);
    }
}
