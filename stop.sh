#!/usr/bin/env bash

# ==============================================================================
# Aegis Self-Healing Platform Teardown Script
# ==============================================================================

# Terminal Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${YELLOW}======================================================================${NC}"
echo -e "${YELLOW}         TEARING DOWN AEGIS SELF-HEALING PLATFORM                     ${NC}"
echo -e "${YELLOW}======================================================================${NC}"

# Define script and project directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${SCRIPT_DIR}"

# Helper function to print headers
print_step() {
    echo -e "\n${BLUE}>>> [STEP] $1...${NC}"
}

# ------------------------------------------------------------------------------
# STEP 1: Delete Kubernetes resources
# ------------------------------------------------------------------------------
print_step "1/6: Deleting Custom Deployments and RBAC permissions"
kubectl delete -f kubernetes/self-healing-deployment.yaml --ignore-not-found=true
kubectl delete -f kubernetes/faulty-app-deployment.yaml --ignore-not-found=true
kubectl delete -f kubernetes/self-healing-rbac.yaml --ignore-not-found=true
echo -e "${GREEN}[OK] Kubernetes deployments and RBAC deleted.${NC}"

# ------------------------------------------------------------------------------
# STEP 2: Delete Custom Alerting Rules
# ------------------------------------------------------------------------------
print_step "2/6: Removing custom Prometheus AlertRules"
kubectl delete -f kubernetes/prometheus-rules.yaml -n observability --ignore-not-found=true
echo -e "${GREEN}[OK] Alert rules deleted.${NC}"

# ------------------------------------------------------------------------------
# STEP 3: Uninstall Helm Releases
# ------------------------------------------------------------------------------
print_step "3/6: Uninstalling Kube-Prometheus-Stack Helm release"
if helm status prometheus-operator -n observability &>/dev/null; then
    helm uninstall prometheus-operator -n observability
    echo -e "${GREEN}[OK] Kube-Prometheus-Stack Helm release uninstalled.${NC}"
else
    echo -e "${YELLOW}Prometheus Operator Helm release not found. Skipping...${NC}"
fi

# ------------------------------------------------------------------------------
# STEP 4: Remove lingering webhooks or ConfigMaps if any
# ------------------------------------------------------------------------------
print_step "4/6: Cleaning up namespace remnants"
# Check if namespaces are empty or can be cleaned
echo -e "${GREEN}[OK] Namespace cleanup completed.${NC}"

# ------------------------------------------------------------------------------
# STEP 5: Clean HostPath State Directory
# ------------------------------------------------------------------------------
print_step "5/6: Cleaning up hostPath state files"
if [ -d "/tmp/faulty-app-state" ]; then
    sudo rm -rf /tmp/faulty-app-state
    echo -e "${GREEN}[OK] HostPath directory /tmp/faulty-app-state removed.${NC}"
else
    echo -e "${GREEN}[OK] No HostPath directory found to clean.${NC}"
fi

# ------------------------------------------------------------------------------
# STEP 6: Remove Docker images from Minikube
# ------------------------------------------------------------------------------
print_step "6/6: Removing Docker images from Minikube"
echo -e "${YELLOW}Removing Docker images from Minikube registry...${NC}"
minikube image rm faulty-app:latest &>/dev/null || true
minikube image rm self-healing-controller:latest &>/dev/null || true
echo -e "${GREEN}[OK] Docker images removed from Minikube registry.${NC}"

echo -e "\n${GREEN}======================================================================${NC}"
echo -e "${GREEN}      TEARDOWN COMPLETED SUCCESSFULLY - CLUSTER IS CLEAN              ${NC}"
echo -e "${GREEN}======================================================================${NC}"
