# Databricks notebook source
# MAGIC %md
# MAGIC # Retail C360 on Azure: how Databricks connects to each Azure service
# MAGIC
# MAGIC This version of the dbdemos **lakehouse-retail-c360** demo keeps the same business story
# MAGIC (predict churn from customer, order, and app data) but replaces the "files in a volume"
# MAGIC ingestion with **real Azure sources**:
# MAGIC
# MAGIC | Source | Azure service | How Databricks connects | Ingestion |
# MAGIC |---|---|---|---|
# MAGIC | CRM users | **ADLS Gen2** `landing` container | Access Connector (managed identity) → storage credential → external location + external volume | **Auto Loader** with **managed file events** |
# MAGIC | ERP orders | **Azure SQL Database** `erp` | UC connection → foreign catalog, over a **private endpoint** (workspace VNet, or NCC for serverless) | **Lakehouse Federation** (zero-copy) |
# MAGIC | App clickstream | **Azure Event Hubs** `app-events` | Kafka endpoint `:9093`, SAS connection string in **Key Vault** | **Structured Streaming** (Kafka source) |
# MAGIC | Secrets | **Azure Key Vault** | Key Vault-backed secret scope | `dbutils.secrets.get` |
# MAGIC | Lakehouse tables | **ADLS Gen2** `lakehouse` container | Catalog managed storage location | Delta, governed by UC |
# MAGIC
# MAGIC Walk through each connection below, then open the **c360_azure_ingestion** pipeline.

# COMMAND ----------

dbutils.widgets.text("catalog", "c360_azure")
dbutils.widgets.text("schema", "retail")
dbutils.widgets.text("foreign_catalog", "azsql_erp")
dbutils.widgets.text("secret_scope", "c360-kv")
catalog = dbutils.widgets.get("catalog")
schema = dbutils.widgets.get("schema")
foreign_catalog = dbutils.widgets.get("foreign_catalog")
scope = dbutils.widgets.get("secret_scope")
landing = f"/Volumes/{catalog}/{schema}/landing"

# COMMAND ----------

# MAGIC %md ## 1. ADLS Gen2: no keys, no mounts, just a managed identity
# MAGIC The storage credential wraps the Azure **Access Connector**'s managed identity. External
# MAGIC locations grant access to specific `abfss://` paths, and the `landing` volume exposes the
# MAGIC container as governed files.

# COMMAND ----------

display(spark.sql("SHOW STORAGE CREDENTIALS"))

# COMMAND ----------

display(spark.sql("SHOW EXTERNAL LOCATIONS"))

# COMMAND ----------

# Same container that Azure-side tools (ADF, Logic Apps, az CLI, Storage Explorer) write to.
display(dbutils.fs.ls(f"{landing}/crm/users")[:10])
print(len(dbutils.fs.ls(f"{landing}/crm/users")), "CRM files currently landed")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Catalog managed storage lives in *your* ADLS account
# MAGIC Every bronze, silver, and gold table the pipeline creates is Delta in the `lakehouse`
# MAGIC container of your storage account, not in Databricks-owned storage.

# COMMAND ----------

display(spark.sql(f"DESCRIBE CATALOG EXTENDED {catalog}"))

# COMMAND ----------

# MAGIC %md ## 3. Azure Key Vault-backed secret scope
# MAGIC Secrets stay in Key Vault (rotation, RBAC, audit in Azure). Databricks reads them at run
# MAGIC time, and values are redacted in notebook output.

# COMMAND ----------

print(dbutils.secrets.listScopes())
print([s.key for s in dbutils.secrets.list(scope)])
print("eventhub-connection-string =", dbutils.secrets.get(scope, "eventhub-connection-string"))  # shows [REDACTED]

# COMMAND ----------

# MAGIC %md ## 4. Azure SQL Database through Lakehouse Federation
# MAGIC The ERP `orders` table is queried **in place**. No copy job, and the query is pushed down to
# MAGIC Azure SQL. Traffic goes over a **private endpoint**: one in the workspace VNet for classic
# MAGIC compute, and one created by the workspace's Network Connectivity Configuration (NCC) for serverless.

# COMMAND ----------

display(spark.sql(f"SHOW SCHEMAS IN {foreign_catalog}"))

# COMMAND ----------

display(spark.sql(f"""
  SELECT date_trunc('day', transaction_date) AS day, count(*) AS orders, sum(amount) AS revenue
  FROM {foreign_catalog}.dbo.orders
  GROUP BY 1 ORDER BY 1 DESC LIMIT 14
"""))

# COMMAND ----------

# MAGIC %md ## 5. Azure Event Hubs via the Kafka endpoint
# MAGIC Event Hubs speaks the Kafka protocol on port 9093, so Databricks uses its built-in Kafka
# MAGIC connector. Peek at the most recent events (batch read, no checkpoint).

# COMMAND ----------

dbutils.widgets.text("eventhub_namespace", "")
dbutils.widgets.text("eventhub_name", "app-events")
ns = dbutils.widgets.get("eventhub_namespace")
hub = dbutils.widgets.get("eventhub_name")
conn = dbutils.secrets.get(scope, "eventhub-connection-string")

from pyspark.sql import functions as F
peek = (
    spark.read.format("kafka")
    .option("kafka.bootstrap.servers", f"{ns}.servicebus.windows.net:9093")
    .option("subscribe", hub)
    .option("kafka.security.protocol", "SASL_SSL")
    .option("kafka.sasl.mechanism", "PLAIN")
    .option("kafka.sasl.jaas.config",
            'kafkashaded.org.apache.kafka.common.security.plain.PlainLoginModule required '
            f'username="$ConnectionString" password="{conn}";')
    .option("startingOffsets", "earliest")
    .load()
    .select("partition", "offset", "timestamp", F.col("value").cast("string").alias("event_json"))
)
display(peek.orderBy(F.col("timestamp").desc()).limit(20))

# COMMAND ----------

# MAGIC %md ## 6. Results: one gold table built from three Azure sources

# COMMAND ----------

display(spark.sql(f"SELECT * FROM {catalog}.{schema}.c360_ingestion_summary"))

# COMMAND ----------

display(spark.sql(f"""
  SELECT country, platform, count(*) AS customers, round(avg(churn), 3) AS churn_rate,
         round(avg(total_amount), 1) AS avg_spend, round(avg(event_count), 1) AS avg_events
  FROM {catalog}.{schema}.churn_features
  GROUP BY ALL ORDER BY customers DESC
"""))
