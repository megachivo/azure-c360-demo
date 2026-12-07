# Databricks notebook source
# MAGIC %md
# MAGIC <img src="https://raw.githubusercontent.com/megachivo/azure-c360-demo/main/docs/images/01_architecture.png" style="width:100%;max-width:1400px">
# MAGIC
# MAGIC # Retail C360 on Azure: Databricks ⇄ Azure ingestion workshop
# MAGIC
# MAGIC This workshop takes the public **dbdemos [lakehouse-retail-c360](https://notebooks.databricks.com/demos/lakehouse-retail-c360/index.html)**
# MAGIC churn use case and rebuilds its **data ingestion** on real Azure services. In the original,
# MAGIC every source is a file dropped in a volume. Here, each source lives where it would at a
# MAGIC customer: in ADLS, Azure SQL, and Event Hubs.
# MAGIC
# MAGIC | Source | Original dbdemos | This workshop (Azure) | Databricks feature |
# MAGIC |---|---|---|---|
# MAGIC | **CRM customers** | JSON in a volume | **ADLS Gen2** `landing/crm/users` | Auto Loader + **managed file events** |
# MAGIC | **ERP orders** | JSON in a volume | **Azure SQL Database** `erp.dbo.orders` | **Lakehouse Federation** over **Private Link** |
# MAGIC | **App clickstream** | CSV in a volume | **Azure Event Hubs** `app-events` | **Structured Streaming** (Kafka endpoint) |
# MAGIC | **Secrets** | n/a | **Azure Key Vault** | Key Vault-backed **secret scope** |
# MAGIC | **Tables** | Databricks-managed storage | **ADLS Gen2** `lakehouse` container | Catalog **managed storage** in your account |

# COMMAND ----------

# MAGIC %md
# MAGIC ## Agenda
# MAGIC
# MAGIC | # | Notebook | What you'll learn | Time |
# MAGIC |---|---|---|---|
# MAGIC | 01 | **Connect Databricks to Azure** | Access Connector → storage credential → external locations; Key Vault scope; UC connection | 10 min |
# MAGIC | 02 | **Ingest ADLS with Auto Loader** | File events, exactly-once, schema evolution, hands-on stream | 10 min |
# MAGIC | 03 | **Query Azure SQL with Federation** | Foreign catalog, pushdown, Private Link, live data | 8 min |
# MAGIC | 04 | **Stream from Event Hubs** | Kafka endpoint, offsets, at-least-once → dedup | 8 min |
# MAGIC | 05 | **Lakeflow pipeline: bronze → silver → gold** | Declarative pipeline, expectations, event log, lineage | 10 min |
# MAGIC | 06 | **Live: incremental ingestion** | New data in all three Azure sources → only the delta is processed | 10 min |
# MAGIC | 07 | **Results & next steps** | `churn_features`, everything as code, production checklist | 5 min |
# MAGIC
# MAGIC <div style="border-left:6px solid #FF3621;background:#FFF1EE;padding:12px 16px;border-radius:8px">
# MAGIC <b>Before you start</b><br>
# MAGIC 1. Attach every notebook to the <b>c360-presenter</b> cluster (Azure SQL is reached over a private endpoint in the workspace VNet).<br>
# MAGIC 2. The infrastructure (Terraform), seed data and bundle are already deployed: see the repo <a href="https://github.com/megachivo/azure-c360-demo">megachivo/azure-c360-demo</a>.<br>
# MAGIC 3. Hands-on exercises write to a separate <code>workshop</code> schema, so they never change the demo's pipeline tables.
# MAGIC </div>

# COMMAND ----------

# MAGIC %md
# MAGIC ## Check the environment
# MAGIC `_config` discovers everything from the deployed pipeline and prints it.

# COMMAND ----------

# MAGIC %run ./_config

# COMMAND ----------

displayHTML(f"""
<h3>Quick links</h3>
<ul style="font-size:15px;line-height:1.9">
  <li>{link('Pipeline c360_azure_ingestion', f'/pipelines/{PIPELINE_ID}')}</li>
  <li>{link(f'Catalog {CATALOG}', f'/explore/data/{CATALOG}')}</li>
  <li>{link(f'Foreign catalog {FOREIGN_CATALOG}', f'/explore/data/{FOREIGN_CATALOG}')}</li>
  <li>{link('Landing volume', '/explore/data/volumes/' + LANDING.replace('/Volumes/', ''))}</li>
</ul>""")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Where we start: rows landed per Azure source

# COMMAND ----------

display(spark.table(f"{CATALOG}.{SCHEMA}.c360_ingestion_summary"))

# COMMAND ----------

# MAGIC %md
# MAGIC ➡️ Next: **[01 · Connect Databricks to Azure]($./01_Connect_Databricks_to_Azure)**
