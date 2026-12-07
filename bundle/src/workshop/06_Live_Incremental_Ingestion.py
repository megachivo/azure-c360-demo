# Databricks notebook source
# MAGIC %md
# MAGIC # 06 · Live: new data arrives in Azure → incremental ingestion
# MAGIC
# MAGIC Each Azure source produces **new data** right now, and one pipeline update processes **only that delta**.
# MAGIC
# MAGIC <img src="https://raw.githubusercontent.com/megachivo/azure-c360-demo/main/docs/images/08_live_incremental.png" style="width:100%;max-width:1400px">
# MAGIC
# MAGIC > Presenting with two people? Presenter 1 can run steps 2–3 from a terminal instead
# MAGIC > (`scripts/drop_new_users.sh 5`, `scripts/seed_azure_sql.py --mode incremental`), so the audience
# MAGIC > sees the data come from the Azure side.

# COMMAND ----------

# MAGIC %run ./_config

# COMMAND ----------

dbutils.widgets.text("new_crm_files", "5", "1 · New CRM files")
dbutils.widgets.text("new_orders", "2000", "2 · New ERP orders")
dbutils.widgets.text("events_wave", "4", "3 · Events wave (4+ = fresh)")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 1 · Snapshot: what's there before

# COMMAND ----------

before = summary_counts()
display(spark.createDataFrame(list(before.items()), "azure_source string, rows long"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 2 · New CRM export files land in ADLS
# MAGIC Each new blob fires `BlobCreated` → Event Grid → the managed queue → Auto Loader.

# COMMAND ----------

landed = dbutils.notebook.run("../simulators/02_drop_new_crm_files", 600,
                              {"landing_volume": LANDING, "files": dbutils.widgets.get("new_crm_files")})
print("landed in crm/users:", landed)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 3 · New orders are written to the ERP (Azure SQL)
# MAGIC We insert orders for existing customers with a JDBC write over the **private endpoint**. That's the
# MAGIC "ERP application" side. Then we read them back through **federation**: they're visible right away.

# COMMAND ----------

from pyspark.sql import functions as F

n_orders = int(dbutils.widgets.get("new_orders"))
new_orders = (spark.table(f"{CATALOG}.{SCHEMA}.churn_users").select("user_id").orderBy(F.rand()).limit(n_orders)
              .select(F.expr("uuid()").alias("id"), "user_id",
                      F.expr("current_timestamp() - make_interval(0,0,0,0,0, cast(rand()*120 AS INT), 0)").alias("transaction_date"),
                      F.expr("cast(1 + rand()*4 AS INT)").alias("item_count"),
                      F.expr("cast(10 + rand()*290 AS INT)").alias("amount")))
url, props = azure_sql_jdbc()
new_orders.write.jdbc(url, "dbo.orders", mode="append", properties=props)
print(f"inserted {n_orders:,} orders into Azure SQL dbo.orders")

display(spark.sql(f"""SELECT count(*) AS orders_in_erp, max(transaction_date) AS latest_order,
                         count_if(transaction_date > current_timestamp() - INTERVAL 3 HOURS) AS last_3h
                      FROM {FOREIGN_CATALOG}.dbo.orders"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 4 · The app publishes new clickstream events to Event Hubs
# MAGIC Wave 4+ generates fresh synthetic events (new ids, timestamp = now), so it's always new data.

# COMMAND ----------

sent = dbutils.notebook.run("../simulators/01_send_events_to_eventhubs", 900, {
    "landing_volume": LANDING, "secret_scope": SECRET_SCOPE, "eventhub_namespace": EH_NAMESPACE,
    "eventhub_name": EH_NAME, "wave": dbutils.widgets.get("events_wave")})
print(f"published {int(sent):,} events to Event Hubs '{EH_NAME}'")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 5 · One pipeline update
# MAGIC We trigger the pipeline with the SDK (same as clicking **Start**) and wait. On the classic cluster,
# MAGIC start-up takes about 5 minutes. Open the graph to watch it live.

# COMMAND ----------

import time
from databricks.sdk.service.pipelines import UpdateInfoState

update_id = w.pipelines.start_update(PIPELINE_ID).update_id
displayHTML(f"Started update <code>{update_id}</code>: {link('watch it in the pipeline graph', f'/pipelines/{PIPELINE_ID}/updates/{update_id}')}")
while True:
    state = w.pipelines.get_update(PIPELINE_ID, update_id).update.state
    if state in (UpdateInfoState.COMPLETED, UpdateInfoState.FAILED, UpdateInfoState.CANCELED):
        break
    time.sleep(20)
print("update", update_id, "→", state.value)
assert state == UpdateInfoState.COMPLETED, "update did not complete; check the pipeline event log"

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 6 · Only the delta was processed
# MAGIC Rows each flow wrote **in this update**, from the pipeline event log:

# COMMAND ----------

written = flow_rows_written(update_id)
display(spark.createDataFrame(sorted(written.items()), "flow string, rows_written_this_update long"))

# COMMAND ----------

after = summary_counts()
display(spark.createDataFrame([(k, before.get(k, 0), v, v - before.get(k, 0)) for k, v in after.items()],
                              "azure_source string, before long, after long, new_rows long"))

# COMMAND ----------

# MAGIC %md
# MAGIC ### What just happened
# MAGIC | Source | New data | How the pipeline knew |
# MAGIC |---|---|---|
# MAGIC | ADLS Gen2 | new CRM files | file events in the managed queue → Auto Loader read only those files |
# MAGIC | Azure SQL | new orders | federated read of the live ERP table (materialized view recomputed) |
# MAGIC | Event Hubs | new events | Kafka offsets past the last checkpoint |
# MAGIC
# MAGIC Bronze streaming tables appended **only the delta**, and silver/gold were refreshed on top.
# MAGIC
# MAGIC ➡️ Next: **[07 · Results & next steps]($./07_Results_and_Next_Steps)**
