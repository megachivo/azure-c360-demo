# Retail C360 on Azure: Databricks ⇄ Azure ingestion demo

A rework of the dbdemos **[lakehouse-retail-c360](https://notebooks.databricks.com/demos/lakehouse-retail-c360/index.html)**
demo. The business story stays the same: predict customer churn from CRM, ERP, and app data.
The ingestion layer is rebuilt on **real Azure services** in place of files dropped in a volume.

| C360 source | Original dbdemos | This demo (Azure) | Databricks feature |
|---|---|---|---|
| CRM users | JSON in a UC Volume | **ADLS Gen2** `landing/crm/users` | **Auto Loader + managed file events** (Event Grid + queue managed by Databricks) |
| ERP orders | JSON in a UC Volume | **Azure SQL Database** `erp.dbo.orders` | **Lakehouse Federation** (foreign catalog), serverless → **Private Link** via NCC |
| App clickstream | CSV in a UC Volume | **Azure Event Hubs** `app-events` | **Structured Streaming** on the Kafka endpoint |
| Credentials | none | **Azure Key Vault** | Key Vault-backed **secret scope** |
| Lakehouse tables | Databricks-managed storage | **ADLS Gen2** `lakehouse` container | Catalog **managed storage location** |
| Identity to storage | none | **Access Connector** (managed identity) | UC **storage credential** + **external locations** |

The pipeline is a **Lakeflow Spark Declarative Pipeline** (serverless) deployed with a **Declarative
Automation Bundle**. All Azure and Unity Catalog plumbing is **Terraform**.
Table names match the original (`churn_users_bronze`, `churn_orders_bronze`, `churn_app_events`,
`churn_users`, `churn_orders`, `churn_features`), so the dbdemos notebooks for governance, ML,
AI/BI, and Genie run on top of `c360_azure.retail` unchanged.

```
             Azure subscription (rg-<prefix>-<suffix>)                         Azure Databricks workspace
 ┌──────────────────────────────────────────────────────┐        ┌────────────────────────────────────────────────┐
 │ ADLS Gen2  landing/crm/users/*.json ─ Event Grid ─▶ queue ───────▶ Auto Loader (useManagedFileEvents)        │
 │            lakehouse/  (UC managed Delta)  ◀──────────────────── churn_* tables  (catalog c360_azure)        │
 │ Access Connector (MI) ───────────── storage credential / external locations / volume                        │
 │ Azure SQL  erp.dbo.orders ◀── private endpoint (NCC) ─────────── foreign catalog azsql_erp  → MV bronze     │
 │ Event Hubs app-events :9093 (Kafka) ──────────────────────────── readStream.format("kafka") → ST bronze      │
 │ Key Vault  eventhub-connection-string, sql-* ─────────────────── secret scope c360-kv                        │
 └──────────────────────────────────────────────────────┘        │  silver: churn_users, churn_orders            │
                                                                 │  gold:   churn_features, c360_ingestion_summary│
                                                                 └────────────────────────────────────────────────┘
```

## Layout

```
infra/terraform/   Azure (RG, ADLS, Access Connector, Event Hubs, Azure SQL, Key Vault, RBAC)
                   + UC (storage credential, external locations w/ file events, catalog, volume,
                   KV secret scope, SQL connection + foreign catalog) + NCC private endpoint
bundle/            DAB: pipeline + jobs (initial load, live tick, tour); targets dev (serverless) / classic
  src/pipeline/transformations/  01_bronze.py  02_silver.py  03_gold.py
  src/simulators/  01_send_events_to_eventhubs.py   02_drop_new_crm_files.py
  src/notebooks/   00_azure_connections_tour.py     (walk-through of every connection)
scripts/           seed_data.sh, seed_azure_sql.py, drop_new_users.sh, allow_my_ip.sh,
                   reset_demo.sh, approve_private_endpoints.sh, teardown.sh
docs/LIVE_DEMO_GUIDE.md  step-by-step run of show for a live session
```

## Prerequisites

- An Azure Databricks workspace (Premium, Unity Catalog) and an Azure subscription in the **same region**.
- `az login` into the tenant that owns both (Terraform, the Databricks CLI, and the KV-backed scope all use your Entra token).
- Rights to create role assignments in the subscription and storage credentials in the metastore.
- **Account admin** for the NCC private endpoint. Without it, see [Without account admin](#without-account-admin).
- Terraform ≥ 1.6, Databricks CLI ≥ 0.250, Python 3.10+.

## Deploy

```bash
# 0. CLI profile for the workspace (az CLI auth, no PAT)
cat >> ~/.databrickscfg <<EOF
[azure-c360-demo]
host      = https://adb-<id>.<n>.azuredatabricks.net
auth_type = azure-cli
EOF

# 1. Infra + Unity Catalog
cd infra/terraform
cp terraform.tfvars.example terraform.tfvars   # fill in subscription, tenant, host, ids
terraform init && terraform apply              # ~8 min; also writes bundle/.databricks/.../variable-overrides.json

# 2. Seed the Azure sources with the dbdemos C360 dataset
cd ../.. && python3 -m venv .venv && .venv/bin/pip install pymssql
scripts/seed_data.sh                           # ADLS: 80+20 user files, 20 event files; Azure SQL: ~160k orders

# 3. Pipeline + jobs: pick ONE target (both own the same tables)
cd bundle
databricks bundle deploy -t classic -p azure-c360-demo
databricks bundle run c360_azure_initial_load -t classic -p azure-c360-demo   # events wave 1 → Event Hubs, then pipeline
databricks bundle run c360_azure_tour -t classic -p azure-c360-demo           # optional smoke test of every connection
```

### Bundle targets

| Target | Pipeline compute | Path to Azure SQL | Status (2026-12-02 build) |
|---|---|---|---|
| `classic` | Classic cluster in the VNet-injected workspace | Private endpoint in the **workspace VNet** + `privatelink.database.windows.net` zone (`classic_private_endpoint.tf`) | **Verified end to end** |
| `dev` (serverless) | Serverless | **NCC** private endpoint (`ncc.tf`) | NCC rule ESTABLISHED, Azure PE Approved, NCC bound, but serverless DNS still resolved the SQL server to its **public** IP 2.5 h later (*"Client with IP address 20.x is not allowed"*). ADLS and Event Hubs work from serverless. Re-test before relying on it. |

`classic` also deploys **`c360-presenter`**, a single-node cluster that auto-terminates after
30 min. Attach `src/notebooks/00_azure_connections_tour.py` to it during the demo: federated
queries need the VNet path. To move back to serverless: `bundle destroy -t classic`, then
`deploy -t dev`.

> If your laptop's public IP changes (VPN), `scripts/allow_my_ip.sh` re-points the SQL
> firewall rule used by the seeding scripts.

## Presenting it live

Follow **[docs/LIVE_DEMO_GUIDE.md](docs/LIVE_DEMO_GUIDE.md)**: the pre-session checklist, the browser
tabs to open, and six timed sections with what to do, see, and say, plus a Q&A cheat sheet and
troubleshooting. Reset between sessions with `scripts/reset_demo.sh <profile> classic`.

### Live demo loop (summary)

| Moment | Azure side | Databricks side |
|---|---|---|
| New CRM export | `scripts/drop_new_users.sh 5` (az CLI upload to ADLS) | Auto Loader ingests only the 5 new files (file events, no listing) |
| New orders in ERP | `.venv/bin/python scripts/seed_azure_sql.py --mode incremental` | `azsql_erp.dbo.orders` shows them right away, and the MV picks them up |
| New app events | `databricks bundle run c360_azure_live_tick -t classic -p … --params wave=2` | Kafka offsets advance, so only new events land |

`c360_azure_live_tick` does all three Databricks-side moves plus a pipeline refresh in one click.
Waves 2-3 replay the remaining dbdemos events, and wave 4+ generates fresh synthetic events.

## Without account admin

Set `enable_serverless_private_endpoint = false`. Then run the pipeline on classic compute in
your VNet-injected workspace and reach Azure SQL with a private endpoint in that VNet, or with
a firewall rule for its NAT IP. Add `serverless: false` plus a `clusters:` block to
`bundle/resources/c360_pipeline.pipeline.yml`. ADLS (Access Connector) and Event Hubs (public
endpoint, SAS auth) work from serverless with no extra networking.

## Production notes

- **Orders at scale:** federation suits zero-copy and exploration. For high-volume, incremental
  ERP ingestion, use the **Lakeflow Connect SQL Server connector** (CDC / change tracking).
  It keeps the same `churn_orders_bronze` contract.
- **Lock down storage:** set the storage firewall to deny by default, allow the Access Connector
  as a trusted resource instance, and add NCC private endpoints (`dfs`, `blob`) for serverless.
- **Event Hubs auth:** use Entra ID (OAuth) with a UC service credential in place of SAS.
- **Secrets:** rotate in Key Vault. Databricks reads them at run time, and nothing changes in code.

## Cost & teardown

Event Hubs Standard (1 TU) plus Azure SQL S0 cost about USD 1.20/day, and the rest is cents.
`scripts/teardown.sh azure-c360-demo` destroys the bundle, the UC objects, the NCC, and every
Azure resource it created.
