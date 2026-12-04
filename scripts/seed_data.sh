#!/usr/bin/env bash
# Seed the Azure sources with the dbdemos lakehouse-retail-c360 dataset.
#
#   users  (100 JSON files) -> ADLS landing/crm/users          (files 0-79, the initial load)
#                              ADLS landing/_seed/users_incoming (files 80-99, for live drops)
#   events (20 CSV files)   -> ADLS landing/_seed/events        (the simulator publishes them to Event Hubs)
#   orders (10 JSON files)  -> Azure SQL dbo.orders              (files 0-8, file 9 kept for a live insert)
#
# Usage: scripts/seed_data.sh            (run from anywhere after `terraform apply`)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TF="$ROOT/infra/terraform"
DATA="$ROOT/_source/dataset/retail/c360"

if [[ ! -d "$DATA/users" ]]; then
  echo "Downloading the dbdemos C360 dataset..."
  mkdir -p "$ROOT/_source"
  git clone -q --depth 1 --filter=blob:none --sparse https://github.com/databricks-demos/dbdemos-dataset.git "$ROOT/_source/dataset"
  (cd "$ROOT/_source/dataset" && git sparse-checkout set retail/c360/users retail/c360/orders retail/c360/events)
fi

SA=$(terraform -chdir="$TF" output -raw storage_account)
echo "Storage account: $SA"

stage() {  # stage <src-dir> <glob> <from-index> <to-index>   -> prints temp dir
  local tmp; tmp=$(mktemp -d)
  ls "$1" | grep -E "$2" | sort | sed -n "$(( $3 + 1 )),$(( $4 + 1 ))p" | while read -r f; do cp "$1/$f" "$tmp/"; done
  echo "$tmp"
}

upload() {  # upload <local-dir> <destination-path>
  az storage blob upload-batch --auth-mode login --account-name "$SA" \
    -d landing --destination-path "$2" -s "$1" --overwrite --no-progress -o none --only-show-errors
  echo "  uploaded $(ls "$1" | wc -l | tr -d ' ') file(s) -> landing/$2"
}

echo "ADLS: CRM users (initial 80 files)"
upload "$(stage "$DATA/users" '\.json$' 0 79)" crm/users
echo "ADLS: CRM users staged for live drops (20 files)"
upload "$(stage "$DATA/users" '\.json$' 80 99)" _seed/users_incoming
echo "ADLS: app events staged for the Event Hubs simulator (20 files)"
upload "$(stage "$DATA/events" '\.csv$' 0 19)" _seed/events

echo "Azure SQL: ERP orders"
"$ROOT/.venv/bin/python" "$ROOT/scripts/seed_azure_sql.py" --mode initial

echo "Done. Next: cd bundle && databricks bundle deploy -p <profile> && databricks bundle run c360_azure_initial_load -p <profile>"
