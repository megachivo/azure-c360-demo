# Databricks notebook source
# MAGIC %md
# MAGIC # 04 · Stream app events from Azure Event Hubs (Kafka endpoint)
# MAGIC
# MAGIC The web and mobile apps publish clickstream events to **Event Hubs**. Event Hubs speaks the **Kafka
# MAGIC protocol** on port 9093, so Databricks reads it with the built-in Kafka source. The SAS
# MAGIC connection string comes from **Key Vault**.
# MAGIC
# MAGIC <img src="https://raw.githubusercontent.com/megachivo/azure-c360-demo/main/docs/images/06_eventhubs_kafka.png" style="width:100%;max-width:1400px">

# COMMAND ----------

# MAGIC %run ./_config

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 1 · Connection settings (the secret stays redacted)

# COMMAND ----------

opts = eventhubs_kafka_options(subscribe=EH_NAME, startingOffsets="earliest")
for k, v in opts.items():
    print(f"{k:28s} = {v}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 2 · Peek at the latest events (batch read, no checkpoint)
# MAGIC Each Kafka record carries a `value` (our JSON event), plus `partition`, `offset` and the enqueue `timestamp`.

# COMMAND ----------

from pyspark.sql import functions as F
from pyspark.sql.types import StructType, StructField, StringType

raw = spark.read.format("kafka").options(**opts).load()
display(raw.select("partition", "offset", "timestamp", F.col("value").cast("string").alias("event_json"))
           .orderBy(F.col("timestamp").desc()).limit(10))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 3 · Partitions and offsets
# MAGIC Offsets are the stream's position in each partition. Structured Streaming checkpoints them, so a
# MAGIC restart **resumes exactly where it stopped**.

# COMMAND ----------

display(raw.groupBy("partition").agg(F.min("offset").alias("first_offset"), F.max("offset").alias("last_offset"),
                                     F.count("*").alias("events"), F.max("timestamp").alias("latest_enqueued")).orderBy("partition"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 4 · Hands-on: parse + deduplicate into a table
# MAGIC Kafka / Event Hubs delivery is **at-least-once**: producer retries (for example when throttled) can
# MAGIC publish the same event twice. `dropDuplicatesWithinWatermark` keeps exactly one copy per `event_id`.

# COMMAND ----------

EVENT_SCHEMA = StructType([StructField(c, StringType()) for c in
                           ["user_id", "event_id", "platform", "date", "action", "session_id", "url"]])
CKPT = f"{WORKSHOP_VOLUME}/eventhubs_events"
TARGET = f"{WORKSHOP_SCHEMA}.app_events_stream"
dbutils.fs.rm(CKPT, True); spark.sql(f"DROP TABLE IF EXISTS {TARGET}")


def run_stream():
    q = (spark.readStream.format("kafka").options(**opts).option("failOnDataLoss", "false").load()
         .select(F.from_json(F.col("value").cast("string"), EVENT_SCHEMA).alias("e"),
                 F.col("partition").alias("_eh_partition"), F.col("offset").alias("_eh_offset"),
                 F.col("timestamp").alias("_eh_enqueued_at"))
         .select("e.*", "_eh_partition", "_eh_offset", "_eh_enqueued_at")
         .withWatermark("_eh_enqueued_at", "1 hour")
         .dropDuplicatesWithinWatermark(["event_id"])
         .writeStream.option("checkpointLocation", CKPT).trigger(availableNow=True).toTable(TARGET))
    q.awaitTermination()
    n = sum(p["numInputRows"] for p in q.recentProgress)
    print(f"read {n:,} Kafka records this run  |  table now has {spark.table(TARGET).count():,} events")


run_stream()

# COMMAND ----------

display(spark.sql(f"""
  SELECT (SELECT count(*) FROM {TARGET})                     AS events_in_table,
         (SELECT count(DISTINCT event_id) FROM {TARGET})     AS distinct_event_ids,
         {raw.count()}                                       AS records_in_event_hub"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 5 · Restart → resume from the checkpoint
# MAGIC Nothing new was published, so the second run reads **0 records**.

# COMMAND ----------

run_stream()

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 6 · In the pipeline
# MAGIC `churn_app_events` in **01_bronze.py** is the same code declared as a streaming table, with a data
# MAGIC quality expectation on `user_id` / `event_id`.

# COMMAND ----------

display(spark.sql(f"""
  SELECT _eh_partition, count(*) AS events, min(_eh_offset) AS first_offset, max(_eh_offset) AS last_offset,
         count(DISTINCT event_id) AS distinct_ids
  FROM {CATALOG}.{SCHEMA}.churn_app_events GROUP BY ALL ORDER BY 1"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ### Key takeaways
# MAGIC - **Native Kafka connector:** Event Hubs needs no extra library.
# MAGIC - **Secrets in Key Vault:** the connection string never appears in code or output.
# MAGIC - **Checkpointed offsets:** restarts resume exactly, and **dedup** handles at-least-once delivery.
# MAGIC - **Production:** use Entra ID (OAuth) instead of SAS, and size throughput units to the producer rate.
# MAGIC
# MAGIC ➡️ Next: **[05 · Lakeflow pipeline: bronze → silver → gold]($./05_Lakeflow_Pipeline_Medallion)**
