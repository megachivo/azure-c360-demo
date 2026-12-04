"""Gold: churn_features, one row per customer joining all three Azure sources."""
from pyspark import pipelines as dp
from pyspark.sql import functions as F


@dp.materialized_view(comment="Final user table with all information for Analysis / ML")
def churn_features():
    app_events_stats = (
        spark.read.table("churn_app_events")
        .groupBy("user_id")
        .agg(
            F.first("platform").alias("platform"),
            F.count("*").alias("event_count"),
            F.count_distinct("session_id").alias("session_count"),
            F.max(F.to_timestamp("date", "MM-dd-yyyy HH:mm:ss")).alias("last_event"),
        )
    )

    orders_stats = (
        spark.read.table("churn_orders")
        .groupBy("user_id")
        .agg(
            F.count("*").alias("order_count"),
            F.sum("amount").alias("total_amount"),
            F.sum("item_count").alias("total_item"),
            F.max("creation_date").alias("last_transaction"),
        )
    )

    return (
        spark.read.table("churn_users")
        .join(app_events_stats, on="user_id")
        .join(orders_stats, on="user_id")
        .withColumn("days_since_creation", F.datediff(F.current_timestamp(), F.col("creation_date")))
        .withColumn("days_since_last_activity", F.datediff(F.current_timestamp(), F.col("last_activity_date")))
        .withColumn("days_last_event", F.datediff(F.current_timestamp(), F.col("last_event")))
    )


@dp.materialized_view(comment="Row counts per source system, for the 'what landed from Azure' demo moment")
def c360_ingestion_summary():
    def summarize(table, source):
        return spark.read.table(table).agg(
            F.lit(source).alias("azure_source"),
            F.lit(table).alias("bronze_table"),
            F.count("*").alias("rows"),
            F.max("_ingested_at").alias("last_ingested_at"),
        )

    return (
        summarize("churn_users_bronze", "ADLS Gen2 + Auto Loader (file events)")
        .unionByName(summarize("churn_orders_bronze", "Azure SQL DB via Lakehouse Federation"))
        .unionByName(summarize("churn_app_events", "Azure Event Hubs (Kafka)"))
    )
