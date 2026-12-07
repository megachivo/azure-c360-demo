# Databricks notebook source
# MAGIC %md
# MAGIC # 02 · Ingest ADLS Gen2 with Auto Loader + managed file events
# MAGIC
# MAGIC CRM exports land as JSON files in the ADLS `landing` container. **Auto Loader** ingests only
# MAGIC the files it hasn't seen yet. With **managed file events**, it learns about new files from an
# MAGIC Event Grid subscription and queue that Databricks created for the external location, instead
# MAGIC of listing directories.
# MAGIC
# MAGIC <img src="https://raw.githubusercontent.com/megachivo/azure-c360-demo/main/docs/images/04_autoloader_file_events.png" style="width:100%;max-width:1400px">

# COMMAND ----------

# MAGIC %run ./_config

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 1 · Look at the raw files
# MAGIC `read_files` lets you peek at JSON in the volume before building anything.

# COMMAND ----------

display(spark.sql(f"SELECT id, firstname, lastname, country, canal, creation_date, churn FROM read_files('{LANDING}/crm/users', format => 'json') LIMIT 5"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 2 · Hands-on: build your own Auto Loader stream
# MAGIC To keep the demo pipeline untouched, this exercise uses its own folder
# MAGIC `landing/workshop/users/`, a table in the `workshop` schema, and a checkpoint in a scratch volume.
# MAGIC We start by "landing" **3 CRM files** there.

# COMMAND ----------

import time
from pyspark.sql import functions as F

SRC = f"{LANDING}/workshop/users"
CKPT = f"{WORKSHOP_VOLUME}/autoloader_users"
TARGET = f"{WORKSHOP_SCHEMA}.users_autoloader"

# reset the exercise
dbutils.fs.rm(SRC, True); dbutils.fs.rm(CKPT, True); spark.sql(f"DROP TABLE IF EXISTS {TARGET}")
crm_files = sorted(f.path for f in dbutils.fs.ls(f"{LANDING}/crm/users") if f.name.endswith(".json"))
for p in crm_files[:3]:
    dbutils.fs.cp(p, f"{SRC}/{p.split('/')[-1]}")
print("landed:", [f.name for f in dbutils.fs.ls(SRC)])

# COMMAND ----------

# MAGIC %md
# MAGIC The stream: `cloudFiles` = Auto Loader. `useManagedFileEvents` reads file notifications,
# MAGIC `schemaLocation` stores the inferred schema, and `availableNow` processes everything new, then stops.

# COMMAND ----------

def run_autoloader(evolution="addNewColumns"):
    q = (spark.readStream.format("cloudFiles")
         .option("cloudFiles.format", "json")
         .option("cloudFiles.inferColumnTypes", "true")
         .option("cloudFiles.useManagedFileEvents", "true")
         .option("cloudFiles.schemaLocation", CKPT)
         .option("cloudFiles.schemaEvolutionMode", evolution)
         .load(SRC)
         .withColumn("_source_file", F.col("_metadata.file_name"))
         .withColumn("_ingested_at", F.current_timestamp())
         .writeStream
         .option("checkpointLocation", CKPT)
         .option("mergeSchema", "true")
         .trigger(availableNow=True)
         .toTable(TARGET))
    q.awaitTermination()
    new_rows = sum(p["numInputRows"] for p in q.recentProgress)
    total = spark.table(TARGET).count()
    print(f"this run ingested {new_rows:,} rows  |  table now has {total:,} rows")
    return new_rows


def ingest_new_files(timeout_s=240, evolution="addNewColumns"):
    """File notifications are processed asynchronously (usually well under a minute):
    re-run the stream until the new file shows up. Also handles the expected schema-evolution stop."""
    deadline = time.time() + timeout_s
    while True:
        try:
            n = run_autoloader(evolution)
        except Exception as e:
            if "UNKNOWN_FIELD" not in str(e):
                raise
            spark.streams.resetTerminated()  # expected stop: clear it so the cell continues
            print("⏸  stream stopped (expected): new column detected, schema updated in the schema location → restarting")
            continue
        if n > 0 or time.time() > deadline:
            return n
        print("   …waiting for the file notification")
        time.sleep(15)


run_autoloader()
display(spark.sql(f"SELECT _source_file, count(*) AS customers FROM {TARGET} GROUP BY ALL ORDER BY 1"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 3 · Run it again → nothing to do (exactly-once)
# MAGIC The checkpoint remembers which files were ingested. Re-running ingests **0 rows**.

# COMMAND ----------

run_autoloader()

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 4 · A new file arrives → only that file is processed
# MAGIC Writing a blob fires `BlobCreated` → Event Grid → the managed queue. Notifications are processed
# MAGIC asynchronously (typically well under a minute), so `ingest_new_files()` re-runs the stream until the file shows up.

# COMMAND ----------

new = crm_files[3]
dbutils.fs.cp(new, f"{SRC}/{new.split('/')[-1]}")
print("new file landed:", new.split("/")[-1])
ingest_new_files()

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 5 · Schema drift: the CRM adds a column
# MAGIC The CRM team starts exporting `loyalty_tier`. Auto Loader never loses that data:
# MAGIC
# MAGIC | `schemaEvolutionMode` | What happens with a new column |
# MAGIC |---|---|
# MAGIC | `addNewColumns` (default) | the stream stops once, records the new schema, and the restart adds the column. **Inside a Lakeflow pipeline the restart is automatic.** |
# MAGIC | `rescue` | the schema stays fixed, and unexpected fields are kept as JSON in `_rescued_data` with no stop |
# MAGIC
# MAGIC In a notebook we use `rescue`, so the cell runs straight through:

# COMMAND ----------

import json
sample = spark.read.json(crm_files[4]).limit(5).toPandas().to_dict("records")
lines = [json.dumps({**r, "id": f"evolve-{i}", "loyalty_tier": t}, default=str)
         for i, (r, t) in enumerate(zip(sample, ["gold", "silver", "bronze", "gold", "silver"]))]
dbutils.fs.put(f"{SRC}/crm_export_with_loyalty.json", "\n".join(lines), overwrite=True)
ingest_new_files(evolution="rescue")

display(spark.sql(f"""SELECT id, firstname, country, _rescued_data, _rescued_data:loyalty_tier AS loyalty_tier, _source_file
                      FROM {TARGET} WHERE _rescued_data IS NOT NULL"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 6 · The same pattern in the pipeline
# MAGIC `churn_users_bronze` in **01_bronze.py** is this stream declared as a streaming table. The pipeline
# MAGIC manages the checkpoint and schema location for you:
# MAGIC
# MAGIC ```python
# MAGIC @dp.table(comment="Raw CRM user profiles from ADLS Gen2 ...", cluster_by_auto=True)
# MAGIC @dp.expect("Users correct schema", "_rescued_data IS NULL")
# MAGIC def churn_users_bronze():
# MAGIC     return (spark.readStream.format("cloudFiles")
# MAGIC             .option("cloudFiles.format", "json")
# MAGIC             .option("cloudFiles.inferColumnTypes", "true")
# MAGIC             .option("cloudFiles.useManagedFileEvents", "true")
# MAGIC             .load(f"{LANDING}/crm/users"))
# MAGIC ```

# COMMAND ----------

display(spark.sql(f"""
  SELECT regexp_extract(_source_file, '[^/]+$', 0) AS source_file, count(*) AS customers, max(_ingested_at) AS ingested_at
  FROM {CATALOG}.{SCHEMA}.churn_users_bronze GROUP BY ALL ORDER BY ingested_at DESC, source_file LIMIT 10"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ### Key takeaways
# MAGIC - **Incremental & exactly-once:** each file is ingested once, tracked in the checkpoint.
# MAGIC - **File events scale:** no directory listing. One queue per external location, shared by every stream.
# MAGIC - **Schema evolution:** new columns are added automatically, and malformed values go to `_rescued_data`.
# MAGIC - **No keys:** access goes through the Access Connector's managed identity.
# MAGIC
# MAGIC ➡️ Next: **[03 · Query Azure SQL with Federation]($./03_Query_Azure_SQL_with_Federation)**
