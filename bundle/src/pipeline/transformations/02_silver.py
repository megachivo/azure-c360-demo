"""Silver: same business rules as the original dbdemos C360 pipeline."""
from pyspark import pipelines as dp
from pyspark.sql import functions as F


@dp.table(comment="User data cleaned and anonymized for analysis.", cluster_by_auto=True)
@dp.expect_or_drop("user_valid_id", "user_id IS NOT NULL")
def churn_users():
    return (
        spark.readStream.table("churn_users_bronze")
        .select(
            F.col("id").alias("user_id"),
            F.sha1(F.col("email")).alias("email"),
            F.to_timestamp(F.col("creation_date"), "MM-dd-yyyy HH:mm:ss").alias("creation_date"),
            F.to_timestamp(F.col("last_activity_date"), "MM-dd-yyyy HH:mm:ss").alias("last_activity_date"),
            F.initcap(F.col("firstname")).alias("firstname"),
            F.initcap(F.col("lastname")).alias("lastname"),
            F.col("address"),
            F.col("canal"),
            F.col("country"),
            F.col("gender").cast("int").alias("gender"),
            F.col("age_group").cast("int").alias("age_group"),
            F.col("churn").cast("int").alias("churn"),
        )
    )


# Azure SQL already returns typed columns (DATETIME2, INT), so there is no
# string-to-timestamp parsing here, unlike the original JSON version.
@dp.materialized_view(comment="Order data cleaned for analysis (source: Azure SQL ERP).")
@dp.expect_or_drop("order_valid_id", "order_id IS NOT NULL")
@dp.expect_or_drop("order_valid_user_id", "user_id IS NOT NULL")
def churn_orders():
    return (
        spark.read.table("churn_orders_bronze")
        .select(
            F.col("amount").cast("int").alias("amount"),
            F.col("id").alias("order_id"),
            F.col("user_id"),
            F.col("item_count").cast("int").alias("item_count"),
            F.col("transaction_date").cast("timestamp").alias("creation_date"),
        )
    )
