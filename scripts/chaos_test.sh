#!/usr/bin/env bash
set -euo pipefail

NAMESPACE="${NAMESPACE:-aiops}"
LOCAL_PORT="${LOCAL_PORT:-18080}"
WAIT_SECONDS="${WAIT_SECONDS:-65}"

echo "[1/4] Port-forwarding svc/demo-app in namespace ${NAMESPACE} on localhost:${LOCAL_PORT}..."
kubectl port-forward -n "${NAMESPACE}" svc/demo-app "${LOCAL_PORT}:8080" >/tmp/demo-app-pf.log 2>&1 &
PF_PID=$!
trap 'kill "${PF_PID}" >/dev/null 2>&1 || true' EXIT

for _ in $(seq 1 15); do
  if curl -sf "http://localhost:${LOCAL_PORT}/health" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

echo "[2/4] Triggering HTTP 500 errors on /trigger-error to trip High5xxErrorRate..."
for i in $(seq 1 20); do
  curl -s -o /dev/null -w "request %{http_code}\n" "http://localhost:${LOCAL_PORT}/trigger-error" || true
  sleep 0.5
done

echo "[3/4] Waiting ${WAIT_SECONDS}s for Prometheus -> Alertmanager -> /webhook/alertmanager..."
sleep "${WAIT_SECONDS}"

echo "[4/4] Fetching triage-service logs:"
kubectl logs -n "${NAMESPACE}" deployment/triage-service --tail=50
