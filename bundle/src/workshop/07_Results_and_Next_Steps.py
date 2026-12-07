# Databricks notebook source
# MAGIC %md
# MAGIC # 07 · Results & next steps
# MAGIC
# MAGIC `churn_features` is the same gold table the original C360 demo produces, now fed from three Azure
# MAGIC services. Everything that built it is code.

# COMMAND ----------

# MAGIC %run ./_config

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 1 · The business result: one row per customer

# COMMAND ----------

display(spark.sql(f"""
  SELECT user_id, country, platform, canal, age_group, churn,
         order_count, total_amount, event_count, session_count, days_since_last_activity
  FROM {CATALOG}.{SCHEMA}.churn_features LIMIT 10"""))

# COMMAND ----------

import matplotlib.pyplot as plt

pdf = spark.sql(f"""
  SELECT country, platform, count(*) AS customers, avg(churn) AS churn_rate, avg(total_amount) AS avg_spend
  FROM {CATALOG}.{SCHEMA}.churn_features WHERE platform IS NOT NULL GROUP BY ALL""").toPandas()
piv = pdf.pivot(index="country", columns="platform", values="churn_rate").sort_index()

fig, axes = plt.subplots(1, 2, figsize=(15, 4.8))
colors = ["#1B3139", "#FF3621", "#0078D4", "#00A972", "#C9A227"]
piv.plot.bar(ax=axes[0], color=colors[: len(piv.columns)], width=0.8, edgecolor="white")
axes[0].set_title("Churn rate by country and platform", loc="left", fontsize=13, fontweight="bold", color="#1B3139")
axes[0].set_ylabel("churn rate"); axes[0].set_xlabel(""); axes[0].tick_params(axis="x", rotation=0)
axes[0].yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:.0%}"))
spend = pdf.groupby("country").apply(lambda g: (g.avg_spend * g.customers).sum() / g.customers.sum()).sort_values()
spend.plot.barh(ax=axes[1], color="#0078D4", edgecolor="white")
axes[1].set_title("Average spend per customer (Azure SQL orders)", loc="left", fontsize=13, fontweight="bold", color="#1B3139")
axes[1].set_ylabel("")
for ax in axes:
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="y" if ax is axes[0] else "x", alpha=0.25)
plt.tight_layout(); plt.show()

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 2 · Everything as code
# MAGIC
# MAGIC <img src="https://raw.githubusercontent.com/megachivo/azure-c360-demo/main/docs/images/09_iac_deployment.png" style="width:100%;max-width:1400px">
# MAGIC
# MAGIC ```bash
# MAGIC terraform -chdir=infra/terraform apply                       # Azure + Unity Catalog + private endpoints
# MAGIC scripts/seed_data.sh                                         # dbdemos C360 data → ADLS + Azure SQL
# MAGIC databricks bundle deploy -t classic -p <profile>             # pipeline, jobs, these notebooks
# MAGIC databricks bundle run c360_azure_initial_load -t classic     # events wave 1 + full refresh
# MAGIC ```

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 3 · Continue with the original C360 demo
# MAGIC The table names match dbdemos, so its later chapters run on `c360_azure.retail` unchanged:
# MAGIC
# MAGIC | dbdemos chapter | What it adds |
# MAGIC |---|---|
# MAGIC | 02 · Data governance | UC grants, row filters / column masks, lineage, metric views |
# MAGIC | 03 · AI/BI | churn dashboard + **Genie** space on `churn_features` |
# MAGIC | 04 · Data science | AutoML churn model, registered in UC, batch inference |
# MAGIC | 05 · Generative AI | agent tools over customer data |
# MAGIC
# MAGIC Install them with `dbdemos.install("lakehouse-retail-c360", catalog="c360_azure", schema="retail")`
# MAGIC in a separate schema, or point their notebooks at this one.
# MAGIC
# MAGIC ## Step 4 · Production checklist on Azure
# MAGIC
# MAGIC | Area | Workshop setup | Production recommendation |
# MAGIC |---|---|---|
# MAGIC | ERP ingestion | Federation (zero-copy) | **Lakeflow Connect SQL Server** (CDC / change tracking) for large tables |
# MAGIC | Storage network | public endpoint + managed identity | storage firewall *deny*, Access Connector as trusted instance, **NCC private endpoints** for serverless |
# MAGIC | Event Hubs auth | SAS connection string in Key Vault | **Entra ID (OAuth)** via a UC service credential |
# MAGIC | Compute | classic cluster for Private Link to SQL | serverless + NCC private endpoints |
# MAGIC | Deployment | Terraform + bundle from a laptop | same code from **CI/CD**, one bundle target per environment |
# MAGIC | Governance | owner-only | groups + least-privilege grants per catalog/location; system tables for audit |
# MAGIC
# MAGIC ## Clean up the workshop scratch objects (optional)

# COMMAND ----------

# Uncomment to remove the hands-on tables/files from notebooks 02 and 04 (the demo pipeline is untouched).
# dbutils.fs.rm(f"{LANDING}/workshop", True)
# spark.sql(f"DROP SCHEMA IF EXISTS {WORKSHOP_SCHEMA} CASCADE")
print("Thanks for joining! Repo: https://github.com/megachivo/azure-c360-demo")
