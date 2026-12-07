# Databricks notebook source
# MAGIC %md
# MAGIC # 05 · One Lakeflow Declarative Pipeline: bronze → silver → gold
# MAGIC
# MAGIC The three ingestion patterns from notebooks 02–04 become **one declarative pipeline**. You declare
# MAGIC *what* each table is. Lakeflow handles orchestration, checkpoints, retries, incremental
# MAGIC processing and data quality.
# MAGIC
# MAGIC <img src="https://raw.githubusercontent.com/megachivo/azure-c360-demo/main/docs/images/07_medallion_pipeline.png" style="width:100%;max-width:1400px">

# COMMAND ----------

# MAGIC %run ./_config

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 1 · Open the pipeline graph

# COMMAND ----------

latest = w.pipelines.get(PIPELINE_ID).latest_updates[0]
displayHTML(f"""
<div style="font-size:15px;line-height:1.8">
  <b>Pipeline:</b> {link('c360_azure_ingestion (graph, data quality, event log)', f'/pipelines/{PIPELINE_ID}')}<br>
  <b>Latest update:</b> {latest.update_id} · <b>{latest.state.value}</b> · {latest.creation_time}<br>
  <b>Target:</b> <code>{CATALOG}.{SCHEMA}</code>
</div>""")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 2 · The code: three files, one per layer
# MAGIC These are the actual source files deployed by the bundle (`bundle/src/pipeline/transformations/`).

# COMMAND ----------

import os, html
nb_path = dbutils.notebook.entry_point.getDbutils().notebook().getContext().notebookPath().get()
src_dir = os.path.normpath(os.path.join("/Workspace" + os.path.dirname(nb_path), "..", "pipeline", "transformations"))


def show_source(fname, start_marker=None, max_lines=60):
    with open(os.path.join(src_dir, fname)) as fh:
        lines = fh.read().splitlines()
    if start_marker:
        lines = lines[next(i for i, l in enumerate(lines) if start_marker in l):]
    code = html.escape("\n".join(lines[:max_lines]))
    displayHTML(f'<div style="font-weight:700;margin:6px 0">{fname}</div>'
                f'<pre style="background:#1B3139;color:#F5F7F9;padding:14px;border-radius:10px;font-size:12.5px;overflow:auto">{code}</pre>')


show_source("01_bronze.py", start_marker="# 1) CRM users", max_lines=48)

# COMMAND ----------

show_source("02_silver.py", start_marker="@dp.table", max_lines=45)

# COMMAND ----------

show_source("03_gold.py", start_marker="@dp.materialized_view", max_lines=36)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 3 · What each layer holds

# COMMAND ----------

layers = [("bronze", "churn_users_bronze"), ("bronze", "churn_orders_bronze"), ("bronze", "churn_app_events"),
          ("silver", "churn_users"), ("silver", "churn_orders"), ("gold", "churn_features")]
rows = []
for layer, t in layers:
    kind = w.tables.get(f"{CATALOG}.{SCHEMA}.{t}").table_type.value
    rows.append((layer, t, kind, spark.table(f"{CATALOG}.{SCHEMA}.{t}").count()))
display(spark.createDataFrame(rows, "layer string, table string, type string, rows long"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 4 · Data quality: expectations, straight from the event log
# MAGIC Every update records pass/fail counts per expectation in the pipeline **event log**. Here we read it
# MAGIC through the API. On a SQL warehouse you can also query it with `SELECT … FROM event_log('<pipeline_id>')`
# MAGIC for dashboards and alerts.

# COMMAND ----------

display(spark.createDataFrame(expectation_metrics(),
                              "table string, expectation string, passed long, failed long, failed_pct double"))

# COMMAND ----------

# MAGIC %md
# MAGIC `order_valid_user_id` / `order_valid_id` are **drop** expectations: orphan ERP orders never reach
# MAGIC silver. The others are **warn** expectations: rows are kept, and the metric is tracked.
# MAGIC
# MAGIC ## Step 5 · Lineage: from Azure sources to gold
# MAGIC Unity Catalog captures lineage automatically, from the federated Azure SQL table, the landing
# MAGIC volume and the Kafka stream to `churn_features`.

# COMMAND ----------

displayHTML(f"""<div style="font-size:15px">
  Open {link('churn_features → Lineage tab', f'/explore/data/{CATALOG}/{SCHEMA}/churn_features?activeTab=lineage')}
  and expand upstream to see <code>{FOREIGN_CATALOG}.dbo.orders</code> and the bronze tables.</div>""")
# COMMAND ----------

# MAGIC %md
# MAGIC ### Key takeaways
# MAGIC - **Declarative:** tables are defined in Python. Orchestration, retries and checkpoints are handled for you.
# MAGIC - **Right table type per source:** streaming tables for files and Kafka, a materialized view for the federated ERP.
# MAGIC - **Data quality as code:** expectations with metrics queryable from the event log.
# MAGIC - **Same gold as dbdemos:** the original governance, AutoML, AI/BI and Genie notebooks run on `churn_features`.
# MAGIC
# MAGIC ➡️ Next: **[06 · Live: incremental ingestion]($./06_Live_Incremental_Ingestion)**
