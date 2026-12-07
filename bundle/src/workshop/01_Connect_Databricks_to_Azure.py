# Databricks notebook source
# MAGIC %md
# MAGIC # 01 · Connect Databricks to Azure
# MAGIC
# MAGIC Before ingesting anything, Databricks needs a **secure, governed way into each Azure service**.
# MAGIC Nothing in this workshop uses account keys, SAS tokens, mounts or passwords in code.
# MAGIC
# MAGIC <img src="https://raw.githubusercontent.com/megachivo/azure-c360-demo/main/docs/images/02_connectivity.png" style="width:100%;max-width:1400px">

# COMMAND ----------

# MAGIC %run ./_config

# COMMAND ----------

# MAGIC %md
# MAGIC ## Storage: identity → credential → locations → tables
# MAGIC
# MAGIC <img src="https://raw.githubusercontent.com/megachivo/azure-c360-demo/main/docs/images/03_uc_storage.png" style="width:100%;max-width:1400px">
# MAGIC
# MAGIC ### Step 1 · The storage credential wraps the Access Connector's managed identity
# MAGIC An **Access Connector for Azure Databricks** is an Azure resource with a managed identity. It holds
# MAGIC RBAC roles on the storage account, and Unity Catalog references it as a **storage credential**.

# COMMAND ----------

creds = [c for c in w.storage_credentials.list() if c.azure_managed_identity]
display(spark.createDataFrame(
    [(c.name, c.azure_managed_identity.access_connector_id.split("/")[-1],
      c.azure_managed_identity.access_connector_id.split("/")[4], c.comment) for c in creds],
    "storage_credential string, access_connector string, resource_group string, comment string"))

# COMMAND ----------

# MAGIC %md
# MAGIC ### Step 2 · External locations grant access to specific ADLS paths
# MAGIC One for the **landing** container (raw files, with **file events** on) and one for the
# MAGIC **lakehouse** container (where the catalog's managed tables live).

# COMMAND ----------

vol = w.volumes.read(LANDING.replace("/Volumes/", "").replace("/", "."))
storage_account = vol.storage_location.split("@")[1].split(".")[0]
locs = [l for l in w.external_locations.list() if storage_account in (l.url or "")]
display(spark.createDataFrame(
    [(l.name, l.url, l.credential_name, bool(l.enable_file_events)) for l in locs],
    "external_location string, url string, credential string, file_events_enabled boolean"))

# COMMAND ----------

# MAGIC %md
# MAGIC ### Step 3 · The catalog's managed storage lives in *your* ADLS account
# MAGIC Every bronze, silver and gold table the pipeline creates is Delta in the `lakehouse` container,
# MAGIC in your subscription, governed by Unity Catalog.

# COMMAND ----------

display(spark.sql(f"DESCRIBE CATALOG EXTENDED {CATALOG}").where("info_name in ('Catalog Name','Storage Root','Storage Location','Owner','Comment')"))

# COMMAND ----------

# MAGIC %md
# MAGIC ### Step 4 · The landing container, as a governed volume
# MAGIC The same files any Azure tool (ADF, Logic Apps, az CLI, a partner) writes to the container show
# MAGIC up under `/Volumes/…`, with UC permissions and audit.

# COMMAND ----------

files = dbutils.fs.ls(f"{LANDING}/crm/users")
print(f"{len(files)} CRM export files in {LANDING}/crm/users  (storage: {vol.storage_location})")
display(spark.createDataFrame([(f.name, f.size) for f in files[:8]], "file string, bytes long"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Secrets: Azure Key Vault-backed secret scope
# MAGIC
# MAGIC ### Step 5 · Secrets stay in Key Vault
# MAGIC The `AzureDatabricks` application has the **Key Vault Secrets User** role on the vault. The
# MAGIC scope is a pointer: rotation, RBAC and audit stay in Azure. Values are always redacted in output.

# COMMAND ----------

print("scope:", SECRET_SCOPE)
print("keys :", [s.key for s in dbutils.secrets.list(SECRET_SCOPE)])
print("value:", dbutils.secrets.get(SECRET_SCOPE, "eventhub-connection-string"))  # → [REDACTED]

# COMMAND ----------

# MAGIC %md
# MAGIC ## Azure SQL: UC connection + foreign catalog
# MAGIC
# MAGIC ### Step 6 · The connection holds the credentials, and the foreign catalog exposes the database
# MAGIC Users get `USE CATALOG` / `SELECT` grants on `azsql_erp`, and never see the SQL login.

# COMMAND ----------

conn = w.connections.get(_connection_name())
print(f"connection : {conn.name}  ({conn.connection_type.value})")
print(f"host       : {conn.options.get('host')}:{conn.options.get('port')}")
print(f"catalog    : {FOREIGN_CATALOG} → database '{w.catalogs.get(FOREIGN_CATALOG).options.get('database')}'")
display(spark.sql(f"SHOW SCHEMAS IN {FOREIGN_CATALOG}"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Recap
# MAGIC
# MAGIC | Azure service | How Databricks gets in | Unity Catalog object |
# MAGIC |---|---|---|
# MAGIC | ADLS Gen2 | Access Connector (managed identity) + RBAC | storage credential, external locations, volume, catalog storage |
# MAGIC | Key Vault | `AzureDatabricks` app = *Key Vault Secrets User* | Key Vault-backed secret scope |
# MAGIC | Azure SQL | private endpoint + SQL login held by UC | connection + foreign catalog |
# MAGIC | Event Hubs | Kafka endpoint `:9093`, SAS from Key Vault | used directly in Structured Streaming |
# MAGIC
# MAGIC All of this is created by **Terraform** (`infra/terraform/azure.tf` + `databricks.tf`).
# MAGIC
# MAGIC ➡️ Next: **[02 · Ingest ADLS with Auto Loader]($./02_Ingest_ADLS_with_Auto_Loader)**
