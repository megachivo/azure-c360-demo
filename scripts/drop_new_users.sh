#!/usr/bin/env bash
# Azure-side "new CRM export arrives" moment: move N staged user files into
# landing/crm/users with the az CLI (like ADF, a Logic App, or a partner tool would).
# Each upload fires a BlobCreated event, and Auto Loader (managed file events) picks it up.
#
# Usage: scripts/drop_new_users.sh [N=5]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
N="${1:-5}"
SA=$(terraform -chdir="$ROOT/infra/terraform" output -raw storage_account)
TMP=$(mktemp -d)

names=$(az storage blob list --auth-mode login --account-name "$SA" -c landing \
  --prefix _seed/users_incoming/ --query "[?ends_with(name,'.json')].name" -o tsv | sort | head -n "$N")
[[ -z "$names" ]] && { echo "No staged files left in _seed/users_incoming/ (run the simulator notebook for synthetic ones)."; exit 0; }

for blob in $names; do
  f=$(basename "$blob")
  az storage blob download --auth-mode login --account-name "$SA" -c landing -n "$blob" -f "$TMP/$f" -o none --only-show-errors
  az storage blob upload   --auth-mode login --account-name "$SA" -c landing -n "crm/users/$f" -f "$TMP/$f" -o none --only-show-errors
  az storage blob delete   --auth-mode login --account-name "$SA" -c landing -n "$blob" -o none --only-show-errors
  echo "landed crm/users/$f"
done
