# Live demo guide: Retail C360, Databricks ⇄ Azure ingestion

A step-by-step run of show for presenting this demo live (**~35 min + Q&A**). Each step lists
what to **do**, what the audience should **see**, and what to **say**.

**One-line takeaway for the audience:** *Your data stays in your Azure services and your storage
account. Databricks connects to each one natively and privately, ingests only what's new, and
governs everything in Unity Catalog.*

> Building the environment from scratch? Do the [README → Deploy](../README.md#deploy) steps first.
> This guide assumes `terraform apply`, `scripts/seed_data.sh`, and
> `databricks bundle deploy -t classic` have already run once.

> **Workshop format instead?** The notebooks in `bundle/src/workshop/` (00–07) walk through the same
> story step by step, with diagrams and hands-on exercises. Present them in order on the
> **c360-presenter** cluster. Notebook 06 runs the whole live moment (new files, orders, events,
> pipeline update, delta) from one notebook.

![Architecture](images/01_architecture.png)

---

## Agenda

| # | Section | Time | Where |
|---|---|---|---|
| 1 | The story: dbdemos C360, now on real Azure sources | 3 min | Slides / README diagram |
| 2 | The Azure estate | 3 min | Azure portal |
| 3 | How Databricks connects (identity, storage, secrets, SQL) | 7 min | Catalog Explorer + tour notebook |
| 4 | One declarative pipeline, three ingestion patterns | 7 min | Pipeline UI + code |
| 5 | **Live:** new data arrives in Azure → incremental ingestion | 10 min | Terminal + Azure portal + Databricks |
| 6 | Results and next steps | 3 min | SQL / notebook |
| – | Q&A | – | [Q&A cheat sheet](#qa-cheat-sheet) |

---

## Before the session

### The day before
- [ ] Check that the workspace and Azure resources still exist. **FEVM sandbox workspaces expire**;
      check the expiry date in FEVM.
- [ ] Run a full rehearsal of section 5 once, then reset with
      `scripts/reset_demo.sh <profile> classic` (≈ 12 min). The reset re-sends events wave 1 and
      fully refreshes the pipeline.
- [ ] **Run the reset (or the `c360_azure_initial_load` job) within 24 h of the session.** Event Hubs
      keeps events for only 1 day, so older events expire and `churn_app_events` would start empty.
- [ ] Decide which event **wave** to use live. After a reset, wave 1 is already loaded, so use **2** or **3**
      (each replays dbdemos files and is "new" once per day). Wave 4+ always generates fresh
      synthetic events.

### T-30 min
Run from the repo root:

```bash
az login                                  # same tenant as the workspace + subscription
scripts/allow_my_ip.sh                    # your current IP → Azure SQL firewall (for the seed scripts)
databricks clusters start <c360-presenter-cluster-id> -p <profile>   # or start it in the UI (Compute)
```

- [ ] In **Jobs & Pipelines**, the latest `c360_azure_ingestion` update is **green**.
- [ ] Open `src/notebooks/00_azure_connections_tour.py` (under the bundle's `files/` folder in the
      workspace), attach it to **c360-presenter**, set the widgets (`eventhub_namespace` = your
      `evhns-…` name), and **Run all** once so every cell already shows output.
- [ ] Check staged CRM files are left: `az storage blob list --auth-mode login --account-name <adls> -c landing --prefix _seed/users_incoming/ --query "length(@)"`
      (≥ 5; otherwise run `scripts/reset_demo.sh`).
- [ ] Terminal: font size up, `cd` into the repo, `.venv` present.

### Browser tabs (left to right)
1. **Azure portal** → the demo resource group (`rg-<prefix>-<suffix>`).
2. **Azure portal** → storage account → **Storage browser → Blob containers → landing → crm/users**.
3. **Azure portal** → Event Hubs namespace → **Overview** (Incoming/Outgoing messages chart).
4. **Databricks → Catalog Explorer** → catalog `c360_azure`.
5. **Databricks → Jobs & Pipelines** → `[dev …] c360_azure_ingestion` (graph view).
6. **Databricks → tour notebook** (already run).
7. **Databricks → SQL editor** with the queries from [Appendix A](#appendix-a-queries-to-keep-ready),
   attached to **c360-presenter**. Serverless can't reach Azure SQL in this build (see
   [Troubleshooting](#troubleshooting)).

---

## 1. The story (3 min)

**Do:** Show the architecture diagram in the README (or your slide).

**Say:**
- "This is the public **Retail C360** demo: predict churn from customer profiles, orders, and app
  activity, and build a `churn_features` table for ML and BI."
- "In the original, all three sources are files dropped in a volume. That's not how it looks at a
  customer. Here every source is a **real Azure service**:
  CRM exports land in **ADLS**, orders live in an **Azure SQL** ERP database, and the mobile and web app
  streams clickstream into **Event Hubs**."
- "Everything you'll see is **Terraform + a Declarative Automation Bundle**, so it's repeatable per
  environment and in CI/CD."

---

## 2. The Azure estate (3 min)

**Do:** Tab 1, the resource group.

**See:** Storage account (ADLS Gen2), Access Connector for Azure Databricks, Event Hubs namespace,
SQL server + `erp` database, Key Vault, private DNS zone, private endpoint, Event Grid system topic.

**Say:**
- "This is the customer's Azure estate. Databricks doesn't own any of these resources."
- Point at the **Access Connector**: "A managed identity. This is how Databricks gets into storage:
  no account keys, no SAS tokens, no service-principal secrets to rotate."
- Point at the **private endpoint**: "Azure SQL is reached over Private Link, not the internet."

**Do:** Tab 2, the `landing` container → `crm/users`.
**Say:** "Raw CRM exports. Any Azure tool can write here: ADF, Logic Apps, a partner, a script."

---

## 3. How Databricks connects (7 min)

### 3a. Storage credential & external locations (Catalog Explorer)
**Do:** Tab 4 → **Catalog** (left nav) → gear icon / **External data** →
**Credentials** → `<prefix>_adls_mi`.

**See:** Type *Azure Managed Identity*, the Access Connector resource ID.

**Say:** "Unity Catalog wraps the managed identity as a **storage credential**."

**Do:** **External Locations** → `<prefix>_landing`.

**See:** URL `abfss://landing@<account>.dfs.core.windows.net/`, **File events: Enabled**.

**Say:**
- "An external location grants access to one specific path. **File events** is on: Databricks
  created the **Event Grid subscription and queue** for us with that same identity. Auto Loader
  is told about each new file instead of listing millions of them."
- *(Optional)* Tab 2 → storage account → **Events**: show the Databricks-created subscription.

### 3b. Managed storage in the customer's account
**Do:** Catalog `c360_azure` → **Details**.
**See:** Storage location `abfss://lakehouse@<account>…`.
**Say:** "Every bronze, silver, and gold Delta table lives in **their** ADLS account, governed by UC."

**Do:** `c360_azure` → `retail` → **Volumes** → `landing` → `crm/users`.
**Say:** "Same files as in the Azure portal, now governed: permissions, lineage, audit."

### 3c. Key Vault & Azure SQL (tour notebook)
**Do:** Tab 6, scroll to **§3 Key Vault**.
**See:** scope `c360-kv`, the keys, and the secret printed as `[REDACTED]`.
**Say:** "The secret scope is **backed by Azure Key Vault**. Security teams keep rotation, RBAC,
and audit in Azure, and the code just references the name."

**Do:** §4 **Lakehouse Federation**: `SHOW SCHEMAS IN azsql_erp`, then the daily orders query.
**Say:** "This is a **foreign catalog** over the ERP database. The query is pushed down to Azure
SQL, nothing is copied, and the traffic goes through the private endpoint."
*(Optional)* Catalog Explorer → **External data → Connections** → `<prefix>_azsql_erp`.

**Do:** §5 **Event Hubs** peek.
**Say:** "Event Hubs speaks the **Kafka protocol** on port 9093, so Databricks uses its native
Kafka connector. No extra library or connector license."

---

## 4. One pipeline, three ingestion patterns (7 min)

**Do:** Tab 5, pipeline **graph**.

**See:** `churn_users_bronze`, `churn_orders_bronze`, `churn_app_events` → `churn_users`,
`churn_orders` → `churn_features`, `c360_ingestion_summary`.

**Do:** Open the source (**Edit pipeline** or the bundle's `src/pipeline/transformations/01_bronze.py`)
and walk the three functions:

| Table | Code to highlight | Say |
|---|---|---|
| `churn_users_bronze` | `format("cloudFiles")` + `cloudFiles.useManagedFileEvents` | "Auto Loader: incremental, exactly-once, schema inference and evolution, and with file events, no directory listing at scale." |
| `churn_orders_bronze` | `spark.read.table(f"{FOREIGN_CATALOG}.dbo.orders")` | "That's the whole Azure SQL integration. No JDBC URL, no password in code. UC handles the connection." |
| `churn_app_events` | `format("kafka")`, `dbutils.secrets.get(...)`, `dropDuplicatesWithinWatermark` | "Streaming from Event Hubs with checkpointed offsets. The connection string comes from Key Vault. Event Hubs is at-least-once, so we deduplicate on `event_id`." |

- "Silver and gold are the **original dbdemos logic**, unchanged. Only the *sources* moved to Azure."

**Do:** Click `churn_orders` → **Data quality** tab.
**See:** Rows dropped by `order_valid_user_id` / `order_valid_id`.
**Say:** "The ERP has orphan orders with no customer or no id. The expectations quarantine them
declaratively, and you can see how many were dropped on each run."

---

## 5. Live: new data arrives in Azure (10 min)

The point of this section is that **each Azure source produces new data, and the pipeline
picks up only that delta.**

### 5a. Take a "before" snapshot
**Do:** Tab 7, run [Q1](#appendix-a-queries-to-keep-ready) (`c360_ingestion_summary`).
Write the three numbers on screen or in chat.

### 5b. A new CRM export lands in ADLS (Azure side)
**Do (terminal):**
```bash
scripts/drop_new_users.sh 5
```
**See:** `landed crm/users/part-000xx…json` ×5. Refresh Tab 2: 5 new blobs.
**Say:** "This is the az CLI writing to storage, the way ADF or any other Azure process would. Each new blob
fires an Event Grid event into the queue Databricks manages."

### 5c. New orders are written to the ERP (Azure SQL)
**Do (terminal):**
```bash
.venv/bin/python scripts/seed_azure_sql.py --mode incremental
```
**See:** `inserted 17,808 NEW orders (dated within the last 4 hours)`.

**Do:** Tab 7, run [Q2](#appendix-a-queries-to-keep-ready) (`max(transaction_date)` on `azsql_erp.dbo.orders`).
**Say:** "Federation is live: the new orders are visible right away, with no sync job."

> The incremental order file is a one-shot. After it's loaded, re-running it inserts nothing new.
> `reset_demo.sh` restores it.

### 5d. The app streams new events to Event Hubs, then refresh the pipeline
**Do:** **Jobs & Pipelines** → `[dev …] c360_azure_live_tick` → **Run now with different
parameters** → `wave` = **2** (or **3** / **4+** if already used today) → **Run**.

What the job does:
1. `new_crm_files_to_adls`: drops 10 more staged CRM files (so you'll see 5 + 10 new files).
2. `new_app_events_to_eventhubs`: publishes the wave to Event Hubs through Kafka.
3. `refresh_pipeline`: one pipeline update.

**While it runs (~5-7 min, mostly the classic cluster starting):**
- Tab 3 (Event Hubs) → **Incoming messages** spikes.
- Talk through [Q&A cheat sheet](#qa-cheat-sheet) topics: exactly-once, schema evolution, cost.

> **Short on time?** Skip the job. Run `databricks bundle run c360_azure_live_tick -t classic -p <profile> --params wave=2`
> before the session, and only do 5b + 5c + a pipeline **Start** live.

### 5e. Show that only the delta was processed
**Do:** Tab 5, open the latest update in the pipeline graph and click each bronze table.
**See:** *Rows written* for this update: only the new files, orders, and events, not the full history.
- `churn_users_bronze`: rows from the 15 new files only (~10k)
- `churn_app_events`: the new wave only
- `churn_orders_bronze`: full re-read of the federated table (a materialized view, see Q&A)

**Do:** Tab 7, run Q1 again and compare with the "before" numbers.
**Say:** "Three Azure sources, three ingestion patterns, one declarative pipeline, and only new
data was processed."

---

## 6. Results and next steps (3 min)

**Do:** Tab 7, run [Q3](#appendix-a-queries-to-keep-ready) (churn by country and platform from `churn_features`).

**Say:**
- "This gold table is exactly what the original C360 demo produces, so the rest of that demo
  (UC governance and lineage, AutoML churn model, AI/BI dashboard, Genie) works as-is on
  `c360_azure.retail`."
- "Going to production on Azure, the next steps are:
  - **Lakeflow Connect SQL Server** for high-volume, CDC-based ERP ingestion.
  - Storage firewall + private endpoints for serverless.
  - **Entra ID auth** for Event Hubs in place of SAS.
  - The same bundle deployed to dev, test, and prod from CI/CD."

*(Optional)* Catalog Explorer → `churn_features` → **Lineage**: the graph from ADLS, Azure SQL,
and Event Hubs to gold.

---

## After the session

```bash
scripts/reset_demo.sh <profile> classic     # ready for the next session (~12 min, run within 24 h of it)
# or, when you're done with the demo for good:
scripts/teardown.sh <profile>               # bundle + UC objects + NCC + all Azure resources
```

Cost while it sits idle: about **USD 1.20/day** (Event Hubs Standard + Azure SQL S0). The presenter
cluster auto-terminates after 30 min.

---

## Q&A cheat sheet

| Question | Answer |
|---|---|
| *Why federation for orders and not a copy?* | Zero-copy, always-fresh access for exploration and moderate volumes. For large ERP tables use **Lakeflow Connect SQL Server** (CDC / change tracking) and keep the same `churn_orders_bronze` contract downstream. |
| *Is the orders MV incremental?* | No. A federated source has no change feed, so the MV recomputes from Azure SQL. That's fine at this size, and it's one reason Lakeflow Connect exists. |
| *Event Hubs can deliver duplicates. Do you double count?* | No. The bronze stream runs `dropDuplicatesWithinWatermark(["event_id"])` with a 1-hour watermark. In testing, throttled producer retries published ~53k duplicate events, and the table kept exactly one copy of each. |
| *What happens if a file is uploaded twice / the pipeline fails mid-way?* | Auto Loader and the Kafka source checkpoint progress: **exactly-once** into the streaming tables. |
| *New columns in the CRM export?* | Auto Loader schema evolution adds them. Malformed values go to `_rescued_data`, and an expectation watches for it. |
| *File events vs directory listing?* | Listing gets slow and expensive with millions of files. With **managed file events** Databricks sets up Event Grid + a queue per external location, and every stream on that location shares it. |
| *Where is the data physically?* | In the customer's ADLS account (`lakehouse` container), as Delta. |
| *How are credentials handled?* | Storage: managed identity (Access Connector). Event Hubs and SQL: secrets in Azure Key Vault through a KV-backed scope. Nothing is in code or in the repo. |
| *Network path to Azure SQL?* | Private endpoint. For classic compute it's in the workspace VNet. For serverless it's an NCC private endpoint, a Databricks-managed endpoint that the customer approves on the SQL server. |
| *Serverless?* | ADLS and Event Hubs work from serverless as-is. Serverless → Azure SQL needs the NCC private endpoint (see README; it didn't resolve privately in the original sandbox build). |
| *Cost of the Azure side?* | ~USD 1.20/day for Event Hubs Standard (1 TU) + SQL S0. Storage and Key Vault cost cents. |

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Client with IP address 20.x.x.x is not allowed` on `azsql_erp` | You queried from **serverless** (SQL warehouse / serverless notebook). Use the **c360-presenter** cluster. |
| `Client with IP address <your IP>` from a seed script | Your IP changed (VPN / Wi-Fi). Run `scripts/allow_my_ip.sh`, wait ~30 s, retry. |
| `drop_new_users.sh`: "No staged files left" | Run `scripts/reset_demo.sh`, or use the `02_drop_new_crm_files` simulator (it writes a synthetic export). |
| `seed_azure_sql.py --mode incremental` inserts 0 rows | The incremental file was already loaded. Run `reset_demo.sh`. |
| Events count didn't increase | That wave was already sent in the last 24 h (it gets re-read, not added). Use wave **4+**. |
| Pipeline fails with `CF_MANAGED_FILE_EVENTS_INVALID_CONTINUATION_TOKEN` | File events on the landing location were re-created (e.g. after the storage account was rebuilt). Run `scripts/reset_demo.sh` (full refresh resets the Auto Loader checkpoint). |
| Auto Loader sees no new files at all after rebuilding Azure resources | Re-create the external location: `terraform apply -replace=databricks_external_location.landing -replace=databricks_volume.landing`, then `reset_demo.sh`. |
| `churn_app_events` is empty / 0 events | The events are older than Event Hubs' 1-day retention. Run `scripts/reset_demo.sh` (or the `c360_azure_initial_load` job). |
| Auto Loader picked up nothing | Files must be under `landing/crm/users/` (not `_seed/`). Check the blob names in Tab 2. |
| Pipeline stuck in *Waiting for resources* | The classic cluster is starting (~5 min). Start the update before you start talking about it. |
| `az`/`terraform` auth errors | `az login` again (MFA is enforced in many tenants). The CLI profile uses `auth_type = azure-cli`. |

---

## Appendix A: queries to keep ready

Run on the **c360-presenter** cluster (SQL editor or notebook).

```sql
-- Q1: rows landed per Azure source
SELECT azure_source, rows, last_ingested_at
FROM c360_azure.retail.c360_ingestion_summary;

-- Q2: Azure SQL is live through federation
SELECT count(*) AS orders, max(transaction_date) AS latest_order
FROM azsql_erp.dbo.orders;

-- Q3: the business result
SELECT country, platform, count(*) AS customers,
       round(avg(churn), 3)        AS churn_rate,
       round(avg(total_amount), 1) AS avg_spend,
       round(avg(event_count), 1)  AS avg_events
FROM c360_azure.retail.churn_features
GROUP BY ALL ORDER BY customers DESC;

-- Q4: what Auto Loader ingested, by source file (newest first)
SELECT _source_file, count(*) AS users, max(_ingested_at) AS ingested_at
FROM c360_azure.retail.churn_users_bronze
GROUP BY ALL ORDER BY ingested_at DESC LIMIT 20;

-- Q5: Event Hubs partitions and offsets consumed
SELECT _eh_partition, min(_eh_offset), max(_eh_offset), count(*) AS events
FROM c360_azure.retail.churn_app_events GROUP BY ALL;
```
