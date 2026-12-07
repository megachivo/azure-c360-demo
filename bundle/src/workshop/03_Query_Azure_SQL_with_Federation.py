# Databricks notebook source
# MAGIC %md
# MAGIC # 03 · Query Azure SQL with Lakehouse Federation (over Private Link)
# MAGIC
# MAGIC The ERP's `orders` table lives in **Azure SQL Database**. With **Lakehouse Federation**, Unity
# MAGIC Catalog exposes that database as a **foreign catalog**. You query it in place: no copy job, no
# MAGIC JDBC code, no password in a notebook. Traffic goes over a **private endpoint**.
# MAGIC
# MAGIC <img src="https://raw.githubusercontent.com/megachivo/azure-c360-demo/main/docs/images/05_federation_private_link.png" style="width:100%;max-width:1400px">

# COMMAND ----------

# MAGIC %run ./_config

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 1 · Browse the ERP like any other catalog

# COMMAND ----------

display(spark.sql(f"SHOW TABLES IN {FOREIGN_CATALOG}.dbo"))

# COMMAND ----------

display(spark.sql(f"DESCRIBE TABLE {FOREIGN_CATALOG}.dbo.orders"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 2 · Query live ERP data
# MAGIC This runs against Azure SQL right now. If someone inserts an order, the next query sees it.

# COMMAND ----------

display(spark.sql(f"""
  SELECT count(*) AS orders, count(DISTINCT user_id) AS customers,
         sum(amount) AS revenue, max(transaction_date) AS latest_order
  FROM {FOREIGN_CATALOG}.dbo.orders"""))

# COMMAND ----------

display(spark.sql(f"""
  SELECT date_trunc('DAY', transaction_date) AS day, count(*) AS orders, sum(amount) AS revenue
  FROM {FOREIGN_CATALOG}.dbo.orders
  GROUP BY 1 ORDER BY 1 DESC LIMIT 14"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 3 · Pushdown: Azure SQL does the filtering
# MAGIC The query plan shows the filter and projection are **pushed down** to Azure SQL, so only the
# MAGIC matching rows travel to Databricks.

# COMMAND ----------

plan = spark.sql(f"""
  EXPLAIN FORMATTED
  SELECT user_id, amount FROM {FOREIGN_CATALOG}.dbo.orders WHERE amount > 200 AND item_count >= 3
""").collect()[0][0]
interesting = [ln.strip() for ln in plan.splitlines()
               if any(k in ln for k in ("PushedFilters", "External engine query", "PushedAggregates", "Scan ", "ReadSchema"))]
print("\n".join(interesting) or plan[:2000])

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 4 · Proof that it's private
# MAGIC From this cluster (VNet-injected workspace), the SQL server's hostname resolves through the
# MAGIC `privatelink.database.windows.net` zone to a **10.x private IP**, the private endpoint in the
# MAGIC workspace VNet.

# COMMAND ----------

import socket
host = w.connections.get(_connection_name()).options["host"]
name, aliases, ips = socket.gethostbyname_ex(host)
print(f"{host}\n  aliases : {aliases}\n  address : {ips}")
print("\n✅ private endpoint (10.x)" if all(ip.startswith("10.") for ip in ips) else "\n⚠️ public address: not going through the private endpoint")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 5 · The same table in the pipeline
# MAGIC `churn_orders_bronze` is a **materialized view** over the foreign table. Silver applies
# MAGIC expectations that drop orphan orders (no `id` or no `user_id`):
# MAGIC
# MAGIC ```python
# MAGIC @dp.materialized_view(comment="ERP orders read live from Azure SQL ...")
# MAGIC @dp.expect("Orders have an id", "id IS NOT NULL")
# MAGIC def churn_orders_bronze():
# MAGIC     return spark.read.table(f"{FOREIGN_CATALOG}.dbo.orders")
# MAGIC ```

# COMMAND ----------

display(spark.sql(f"""
  SELECT 'Azure SQL (live)'          AS layer, count(*) AS rows FROM {FOREIGN_CATALOG}.dbo.orders
  UNION ALL SELECT 'bronze (last refresh)', count(*) FROM {CATALOG}.{SCHEMA}.churn_orders_bronze
  UNION ALL SELECT 'silver (validated)',   count(*) FROM {CATALOG}.{SCHEMA}.churn_orders"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ### Key takeaways
# MAGIC - **Zero-copy:** query the ERP where it lives, governed by UC grants on `azsql_erp`.
# MAGIC - **Pushdown:** filters and aggregates run in Azure SQL.
# MAGIC - **Private:** a private endpoint in the workspace VNet (classic), or an NCC private endpoint (serverless).
# MAGIC - **At scale:** for high-volume CDC ingestion, use the **Lakeflow Connect SQL Server connector**
# MAGIC   with the same `churn_orders_bronze` contract.
# MAGIC
# MAGIC ➡️ Next: **[04 · Stream from Event Hubs]($./04_Stream_from_Event_Hubs)**
