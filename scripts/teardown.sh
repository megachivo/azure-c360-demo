#!/usr/bin/env bash
# Remove everything this demo created: bundle resources, then UC + NCC + Azure resources.
# The FEVM workspace itself is not touched (it expires on its own).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PROFILE="${1:?usage: teardown.sh <databricks-profile>}"
for t in classic dev; do (cd "$ROOT/bundle" && databricks bundle destroy -t "$t" --auto-approve -p "$PROFILE") || true; done
terraform -chdir="$ROOT/infra/terraform" destroy -auto-approve
