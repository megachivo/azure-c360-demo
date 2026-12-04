#!/usr/bin/env bash
# Your public IP changed (VPN, Wi-Fi)? Re-point the Azure SQL presenter firewall rule at it.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
terraform -chdir="$ROOT/infra/terraform" apply -auto-approve -input=false \
  -target=azurerm_mssql_firewall_rule.presenter | grep -E 'Apply complete|Error'
