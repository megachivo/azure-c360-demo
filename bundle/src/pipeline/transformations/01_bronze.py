"""Bronze: one Azure-native ingestion pattern per C360 source.

| dbdemos C360 (original)              | This demo (Azure)                                             |
|--------------------------------------|---------------------------------------------------------------|
| users  JSON  in a UC Volume          | CRM exports land in ADLS Gen2 -> Auto Loader + managed file events |
| orders JSON  in a UC Volume          | ERP rows live in Azure SQL DB -> Lakehouse Federation          |
| events CSV   in a UC Volume          | App clickstream on Azure Event Hubs -> Kafka streaming read    |

Table names match the original demo so its downstream notebooks
(governance, ML, AI/BI, Genie) work unchanged.
"""
from pyspark import pipelines as dp
from pyspark.sql import functions as F
from pyspark.sql.types import StructType, StructField, StringType

LANDING = spark.conf.get("c360.landing_volume")
FOREIGN_CATALOG = spark.conf.get("c360.foreign_catalog")
SECRET_SCOPE = spark.conf.get("c360.secret_scope")
EH_NAMESPACE = spark.conf.get("c360.eventhub_namespace")
EH_NAME = spark.conf.get("c360.eventhub_name")


# ---------------------------------------------------------------------------
# 1) CRM users: ADLS Gen2 -> Auto Loader (managed file events)
#    The external location has file events enabled, so Auto Loader reads new
#    file notifications from the Databricks-managed Event Grid + queue instead
#    of listing the directory. Schema is inferred and evolves automatically.
# ---------------------------------------------------------------------------
@dp.table(
    comment="Raw CRM user profiles from ADLS Gen2, ingested incrementally with Auto Loader + managed file events",
    cluster_by_auto=True,
)
@dp.expect("Users correct schema", "_rescued_data IS NULL")
def churn_users_bronze():
    return (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "json")
        .option("cloudFiles.inferColumnTypes", "true")
        .option("cloudFiles.useManagedFileEvents", "true")
        .load(f"{LANDING}/crm/users")
        .select(
            "*",
            F.col("_metadata.file_path").alias("_source_file"),
            F.col("_metadata.file_modification_time").alias("_file_landed_at"),
            F.current_timestamp().alias("_ingested_at"),
        )
    )


# ---------------------------------------------------------------------------
# 2) ERP orders: Azure SQL DB -> Lakehouse Federation (foreign catalog)
#    No copy job, no JDBC code: the pipeline reads the federated table through
#    Unity Catalog, and serverless reaches Azure SQL over an NCC private endpoint.
# ---------------------------------------------------------------------------
@dp.materialized_view(
    comment="ERP orders read live from Azure SQL (dbo.orders) through Lakehouse Federation",
)
@dp.expect("Orders have an id", "id IS NOT NULL")
def churn_orders_bronze():
    return (
        spark.read.table(f"{FOREIGN_CATALOG}.dbo.orders")
        .withColumn("_ingested_at", F.current_timestamp())
    )


# ---------------------------------------------------------------------------
# 3) App events: Azure Event Hubs -> Kafka protocol streaming read
#    The connection string comes from the Azure Key Vault-backed secret scope, and
#    duplicates from at-least-once delivery are dropped on event_id.
# ---------------------------------------------------------------------------
EVENT_SCHEMA = StructType([
    StructField("user_id", StringType()),
    StructField("event_id", StringType()),
    StructField("platform", StringType()),
    StructField("date", StringType()),
    StructField("action", StringType()),
    StructField("session_id", StringType()),
    StructField("url", StringType()),
])


def _eventhubs_kafka_options():
    conn = dbutils.secrets.get(SECRET_SCOPE, "eventhub-connection-string")  # noqa: F821
    jaas = (
        "kafkashaded.org.apache.kafka.common.security.plain.PlainLoginModule required "
        f'username="$ConnectionString" password="{conn}";'
    )
    return {
        "kafka.bootstrap.servers": f"{EH_NAMESPACE}.servicebus.windows.net:9093",
        "subscribe": EH_NAME,
        "kafka.security.protocol": "SASL_SSL",
        "kafka.sasl.mechanism": "PLAIN",
        "kafka.sasl.jaas.config": jaas,
        "kafka.request.timeout.ms": "60000",
        "kafka.session.timeout.ms": "30000",
        "startingOffsets": "earliest",
        "failOnDataLoss": "false",
    }


@dp.table(
    comment="App clickstream events streamed from Azure Event Hubs (Kafka endpoint)",
    cluster_by_auto=True,
)
@dp.expect("App events correct schema", "user_id IS NOT NULL AND event_id IS NOT NULL")
def churn_app_events():
    raw = spark.readStream.format("kafka").options(**_eventhubs_kafka_options()).load()
    return (
        raw.select(
            F.from_json(F.col("value").cast("string"), EVENT_SCHEMA).alias("e"),
            F.col("partition").alias("_eh_partition"),
            F.col("offset").alias("_eh_offset"),
            F.col("timestamp").alias("_eh_enqueued_at"),
        )
        .select("e.*", "_eh_partition", "_eh_offset", "_eh_enqueued_at")
        # Kafka / Event Hubs delivery is at-least-once: producer retries (for example, when
        # throttled) can publish the same event twice. Deduplicate on the business key, keeping
        # state for one hour of event time.
        .withWatermark("_eh_enqueued_at", "1 hour")
        .dropDuplicatesWithinWatermark(["event_id"])
        .withColumn("_ingested_at", F.current_timestamp())
    )
