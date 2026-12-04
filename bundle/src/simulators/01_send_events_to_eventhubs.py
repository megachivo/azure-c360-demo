# Databricks notebook source
# MAGIC %md
# MAGIC # Simulator: publish app clickstream events to Azure Event Hubs
# MAGIC
# MAGIC Replays the dbdemos C360 `events` CSV files (staged in ADLS under `_seed/events`) to the
# MAGIC Event Hub through its **Kafka endpoint**. The Event Hubs connection string is read from the
# MAGIC **Azure Key Vault-backed** secret scope, so it never appears in code.
# MAGIC
# MAGIC | wave | what gets sent |
# MAGIC |------|----------------|
# MAGIC | 1 | files 0-9 (initial history, ~50%) |
# MAGIC | 2 | files 10-14 |
# MAGIC | 3 | files 15-19 |
# MAGIC | 4+ | 2,000 fresh synthetic events (new ids, timestamp = now) so you can keep ticking |

# COMMAND ----------

dbutils.widgets.text("landing_volume", "/Volumes/c360_azure/retail/landing")
dbutils.widgets.text("secret_scope", "c360-kv")
dbutils.widgets.text("eventhub_namespace", "")
dbutils.widgets.text("eventhub_name", "app-events")
dbutils.widgets.text("wave", "1")

landing = dbutils.widgets.get("landing_volume")
scope = dbutils.widgets.get("secret_scope")
eh_ns = dbutils.widgets.get("eventhub_namespace")
eh_name = dbutils.widgets.get("eventhub_name")
wave = int(dbutils.widgets.get("wave"))

# COMMAND ----------

from pyspark.sql import functions as F

seed_files = sorted(f.path for f in dbutils.fs.ls(f"{landing}/_seed/events") if f.path.endswith(".csv"))
waves = {1: seed_files[0:10], 2: seed_files[10:15], 3: seed_files[15:20]}

if wave in waves:
    files = waves[wave]
    events = spark.read.option("header", "true").csv(files)
else:
    # Fresh synthetic events built from real users so they join in churn_features.
    events = (
        spark.read.option("header", "true").csv(seed_files[0])
        .orderBy(F.rand()).limit(2000)
        .withColumn("event_id", F.expr("uuid()"))
        .withColumn("session_id", F.expr("uuid()"))
        .withColumn("date", F.date_format(F.current_timestamp(), "MM-dd-yyyy HH:mm:ss"))
    )
    files = ["<synthetic>"]

print(f"wave={wave}: {len(files)} source file(s)")

# COMMAND ----------

conn = dbutils.secrets.get(scope, "eventhub-connection-string")
kafka_options = {
    "kafka.bootstrap.servers": f"{eh_ns}.servicebus.windows.net:9093",
    "kafka.security.protocol": "SASL_SSL",
    "kafka.sasl.mechanism": "PLAIN",
    "kafka.sasl.jaas.config": (
        "kafkashaded.org.apache.kafka.common.security.plain.PlainLoginModule required "
        f'username="$ConnectionString" password="{conn}";'
    ),
    "kafka.request.timeout.ms": "60000",
    "topic": eh_name,
}

payload = events.select(
    F.col("user_id").cast("string").alias("key"),
    F.to_json(F.struct("user_id", "event_id", "platform", "date", "action", "session_id", "url")).alias("value"),
)
sent = payload.count()
payload.write.format("kafka").options(**kafka_options).save()
print(f"Published {sent:,} events to Event Hub '{eh_name}' on {eh_ns}")
dbutils.notebook.exit(str(sent))
