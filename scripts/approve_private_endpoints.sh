#!/usr/bin/env bash
# Approve pending private endpoint connections that Databricks (NCC) created
# against an Azure resource. Usage: approve_private_endpoints.sh <azure-resource-id>
set -euo pipefail
RESOURCE_ID="$1"
TIMEOUT_SECONDS="${TIMEOUT_SECONDS:-900}"

echo "Waiting for Databricks NCC private endpoint on: $RESOURCE_ID"
deadline=$(( $(date +%s) + TIMEOUT_SECONDS ))
while :; do
  pending=$(az network private-endpoint-connection list --id "$RESOURCE_ID" \
    --query "[?properties.privateLinkServiceConnectionState.status=='Pending'].id" -o tsv 2>/dev/null || true)
  approved=$(az network private-endpoint-connection list --id "$RESOURCE_ID" \
    --query "[?properties.privateLinkServiceConnectionState.status=='Approved'].id" -o tsv 2>/dev/null || true)

  if [[ -n "$pending" ]]; then
    for id in $pending; do
      echo "Approving $id"
      az network private-endpoint-connection approve --id "$id" \
        --description "Approved for Databricks serverless (azure-c360-demo)" -o none
    done
    exit 0
  fi
  if [[ -n "$approved" ]]; then
    echo "Private endpoint already approved."
    exit 0
  fi
  if (( $(date +%s) > deadline )); then
    echo "Timed out waiting for a pending private endpoint connection." >&2
    exit 1
  fi
  sleep 20
done
