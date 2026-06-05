#!/usr/bin/env bash

# ==============================================================================
# Aegis Self-Healing Platform Setup and Deploy Script
# ==============================================================================

set -e

# Terminal Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

echo -e "${CYAN}======================================================================${NC}"
echo -e "${CYAN}         DEPLOYING AEGIS SELF-HEALING PLATFORM                        ${NC}"
echo -e "${CYAN}======================================================================${NC}"

# Define script and project directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${SCRIPT_DIR}"

# Helper function to print headers
print_step() {
    echo -e "\n${BLUE}>>> [STEP] $1...${NC}"
}

# ------------------------------------------------------------------------------
# STEP 1: Create Namespace
# ------------------------------------------------------------------------------
print_step "1/8: Creating observability Namespace"
kubectl create namespace observability --dry-run=client -o yaml | kubectl apply -f -
echo -e "${GREEN}[OK] Namespace 'observability' is ready.${NC}"

# ------------------------------------------------------------------------------
# STEP 2: Configure Helm Repos
# ------------------------------------------------------------------------------
print_step "2/8: Adding and updating Helm Chart Repositories"
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
echo -e "${GREEN}[OK] Helm repositories updated successfully.${NC}"

# ------------------------------------------------------------------------------
# STEP 3: Deploy Kube-Prometheus-Stack (Prometheus, Alertmanager, Grafana)
# ------------------------------------------------------------------------------
print_step "3/8: Deploying Kube-Prometheus-Stack with Webhook Configs"
helm upgrade --install prometheus-operator prometheus-community/kube-prometheus-stack \
    --namespace observability \
    -f kubernetes/prometheus-values.yaml \
    --wait
echo -e "${GREEN}[OK] Kube-Prometheus-Stack deployed successfully.${NC}"

# ------------------------------------------------------------------------------
# STEP 4: Build target app and load into Minikube
# ------------------------------------------------------------------------------
print_step "4/8: Building target application ('faulty-app')"
echo -e "${YELLOW}Building Docker Image 'faulty-app:latest'...${NC}"
docker build -t faulty-app:latest ./faulty-app

echo -e "${YELLOW}Loading Docker Image 'faulty-app:latest' into Minikube...${NC}"
minikube image load faulty-app:latest
echo -e "${GREEN}[OK] Target application image is loaded.${NC}"

# ------------------------------------------------------------------------------
# STEP 5: Build self-healing controller and load into Minikube
# ------------------------------------------------------------------------------
print_step "5/8: Building Self-Healing Controller ('self-healing-controller')"
echo -e "${YELLOW}Building Docker Image 'self-healing-controller:latest'...${NC}"
docker build -t self-healing-controller:latest -f app/Dockerfile .

echo -e "${YELLOW}Loading Docker Image 'self-healing-controller:latest' into Minikube...${NC}"
minikube image load self-healing-controller:latest
echo -e "${GREEN}[OK] Self-healing controller image is loaded.${NC}"

# ------------------------------------------------------------------------------
# STEP 6: Apply RBAC Permissions
# ------------------------------------------------------------------------------
print_step "6/8: Applying Cluster RBAC Roles for Self-Healing Engine"
kubectl apply -f kubernetes/self-healing-rbac.yaml
echo -e "${GREEN}[OK] RBAC privileges configured.${NC}"

# ------------------------------------------------------------------------------
# STEP 7: Deploy Applications and Custom Scrapers/Alert Rules
# ------------------------------------------------------------------------------
print_step "7/8: Deploying Target App & Self-Healing Web Dashboard"
kubectl apply -f kubernetes/faulty-app-deployment.yaml
kubectl apply -f kubernetes/self-healing-deployment.yaml
kubectl apply -f kubernetes/prometheus-rules.yaml -n observability
echo -e "${GREEN}[OK] Application resources and alerting rules applied.${NC}"

# ------------------------------------------------------------------------------
# STEP 8: Verify Rollouts
# ------------------------------------------------------------------------------
print_step "8/8: Verifying rollout status of deployments"
echo -e "${YELLOW}Waiting for faulty-app rollout...${NC}"
kubectl rollout status deployment/faulty-app -n default --timeout=60s

echo -e "${YELLOW}Waiting for self-healing-controller rollout...${NC}"
kubectl rollout status deployment/self-healing-controller -n observability --timeout=60s

# Clean up any residual lockfile on host path to ensure clean start
echo -e "${YELLOW}Ensuring hostPath directory '/tmp/faulty-app-state' is clean...${NC}"
mkdir -p /tmp/faulty-app-state
rm -f /tmp/faulty-app-state/corrupt-state.lock
rm -f /tmp/faulty-app-state/large-dummy-file.tmp

echo -e "${GREEN}[OK] Deployments are online and healthy!${NC}"

# ------------------------------------------------------------------------------
# DEPLOYMENT SUMMARY & DIAGNOSTICS
# ------------------------------------------------------------------------------
echo -e "\n${GREEN}======================================================================${NC}"
echo -e "${GREEN}      AEGIS PLATFORM DEPLOYMENT COMPLETED SUCCESSFULLY                ${NC}"
echo -e "${GREEN}======================================================================${NC}"

MINIKUBE_IP=$(minikube ip)
echo -e "\n${YELLOW}Service Endpoints & Access Info:${NC}"
echo -e "----------------------------------------------------------------------"
echo -e "${CYAN}1. Aegis Self-Healing Dashboard (Premium Web UI)${NC}"
echo -e "   - URL: http://${MINIKUBE_IP}:30500"
echo -e "   - Manual Access: minikube service self-healing-controller -n observability"
echo -e ""
echo -e "${CYAN}2. Prometheus Server Console${NC}"
echo -e "   - Port: Port-forward svc/prometheus-operator-kube-p-prometheus (9090:9090) in 'observability'"
echo -e "   - Cmd: kubectl port-forward svc/prometheus-operator-kube-p-prometheus 9090:9090 -n observability"
echo -e ""
echo -e "${CYAN}3. Alertmanager UI${NC}"
echo -e "   - Port: Port-forward svc/prometheus-operator-kube-p-alertmanager (9093:9093) in 'observability'"
echo -e "   - Cmd: kubectl port-forward svc/prometheus-operator-kube-p-alertmanager 9093:9093 -n observability"
echo -e "----------------------------------------------------------------------\n"
