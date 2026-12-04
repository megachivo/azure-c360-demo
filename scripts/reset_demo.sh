#!/usr/bin/env bash
# Put the demo back to its "initial load" state so you can present it again.
#
#   ADLS      : crm/users keeps only the initial 80 files; files 80-99 are re-staged in
#               _seed/users_incoming; synthetic crm_export_* files are removed
#   Azure SQL : dbo.orders dropped and reloaded with order files 0-8
#   Event Hubs: wave 1 re-sent (retention is only 1 day, so older events have expired)
#   Pipeline  : full refresh (Auto Loader re-reads the 80 files, Kafka re-reads retained events)
#
# Usage: scripts/reset_demo.sh <databricks-profile> [bundle-target=classic]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PROFILE="${1:?usage: reset_demo.sh <databricks-profile> [bundle-target]}"
TARGET="${2:-classic}"
DATA="$ROOT/_source/dataset/retail/c360"
SA=$(terraform -chdir="$ROOT/infra/terraform" output -raw storage_account)

echo "1/3 ADLS: restore landing/crm/users to the initial 80 files"
initial=$(ls "$DATA/users" | grep -E '\.json$' | sort | head -80)
staged=$(ls "$DATA/users" | grep -E '\.json$' | sort | sed -n '81,100p')
current=$(az storage blob list --auth-mode login --account-name "$SA" -c landing --prefix crm/users/ \
  --query "[].name" -o tsv --only-show-errors)
removed=0
for blob in $current; do
  if ! grep -qx "$(basename "$blob")" <<<"$initial"; then
    az storage blob delete --auth-mode login --account-name "$SA" -c landing -n "$blob" -o none --only-show-errors
    removed=$((removed + 1))
  fi
done
echo "  removed $removed non-initial file(s) from crm/users"
tmp=$(mktemp -d); for f in $staged; do cp "$DATA/users/$f" "$tmp/"; done
az storage blob upload-batch --auth-mode login --account-name "$SA" -d landing \
  --destination-path _seed/users_incoming -s "$tmp" --overwrite --no-progress -o none --only-show-errors
echo "  re-staged $(ls "$tmp" | wc -l | tr -d ' ') file(s) in _seed/users_incoming"

echo "2/3 Azure SQL: reload dbo.orders"
"$ROOT/.venv/bin/python" "$ROOT/scripts/seed_azure_sql.py" --mode initial

echo "3/3 Events wave 1 -> Event Hubs, then pipeline full refresh (job c360_azure_initial_load)"
(cd "$ROOT/bundle" && databricks bundle deploy -t "$TARGET" -p "$PROFILE" >/dev/null \
  && databricks bundle run c360_azure_initial_load -t "$TARGET" -p "$PROFILE" 2>&1 | grep -E "Run URL|TERMINATED|FAILED")
echo "Done. Live session: use wave 2 or 3 (wave 1 was just re-sent), or 4+ for synthetic events."
