###############################################################################
# Databricks / Unity Catalog side: how the workspace connects to each Azure service
#
#   Access Connector -> storage credential -> external locations (+ file events)
#                                          -> catalog managed storage in ADLS
#                                          -> external volume over the landing zone
#   Key Vault        -> Key Vault-backed secret scope
#   Azure SQL        -> UC connection -> foreign catalog (Lakehouse Federation)
###############################################################################

# Role assignments take a minute to propagate before UC validates the path.
resource "time_sleep" "rbac_propagation" {
  create_duration = "90s"
  depends_on = [
    azurerm_role_assignment.ac_blob,
    azurerm_role_assignment.ac_queue,
    azurerm_role_assignment.ac_account_contrib,
    azurerm_role_assignment.ac_eventgrid,
  ]
}

resource "databricks_storage_credential" "adls" {
  provider = databricks.workspace
  name     = "${var.prefix}_adls_mi"
  comment  = "Access Connector ${azurerm_databricks_access_connector.this.name} (system-assigned managed identity)"
  azure_managed_identity {
    access_connector_id = azurerm_databricks_access_connector.this.id
  }
  depends_on = [time_sleep.rbac_propagation]
}

locals {
  landing_url   = "abfss://${azurerm_storage_container.landing.name}@${azurerm_storage_account.adls.name}.dfs.core.windows.net/"
  lakehouse_url = "abfss://${azurerm_storage_container.lakehouse.name}@${azurerm_storage_account.adls.name}.dfs.core.windows.net/"
}

# Landing zone with *managed file events*: Databricks creates the Event Grid
# subscription + queue, and Auto Loader uses cloudFiles.useManagedFileEvents.
resource "databricks_external_location" "landing" {
  provider           = databricks.workspace
  name               = "${var.prefix}_landing"
  url                = local.landing_url
  credential_name    = databricks_storage_credential.adls.name
  comment            = "Raw files arriving from source systems (ADLS Gen2 'landing' container)"
  enable_file_events = true
  file_event_queue {
    managed_aqs {
      resource_group  = azurerm_resource_group.this.name
      subscription_id = var.subscription_id
    }
  }
  force_destroy = true
}

resource "databricks_external_location" "lakehouse" {
  provider        = databricks.workspace
  name            = "${var.prefix}_lakehouse"
  url             = local.lakehouse_url
  credential_name = databricks_storage_credential.adls.name
  comment         = "Managed storage root for the ${var.catalog_name} catalog"
  force_destroy   = true
}

resource "databricks_catalog" "c360" {
  provider      = databricks.workspace
  name          = var.catalog_name
  storage_root  = local.lakehouse_url
  comment       = "Retail C360 on Azure: managed tables stored in your ADLS account"
  force_destroy = true
  depends_on    = [databricks_external_location.lakehouse]
}

resource "databricks_schema" "retail" {
  provider      = databricks.workspace
  catalog_name  = databricks_catalog.c360.name
  name          = var.schema_name
  comment       = "C360 bronze / silver / gold"
  force_destroy = true
}

# /Volumes/<catalog>/<schema>/landing  ==  abfss://landing@<account>/
resource "databricks_volume" "landing" {
  provider         = databricks.workspace
  catalog_name     = databricks_catalog.c360.name
  schema_name      = databricks_schema.retail.name
  name             = "landing"
  volume_type      = "EXTERNAL"
  storage_location = databricks_external_location.landing.url
  comment          = "Governed view of the ADLS landing container"
}

# -------------------------------------------------- Key Vault secret scope ---
resource "databricks_secret_scope" "kv" {
  provider = databricks.workspace
  name     = var.secret_scope_name
  keyvault_metadata {
    resource_id = azurerm_key_vault.this.id
    dns_name    = azurerm_key_vault.this.vault_uri
  }
  depends_on = [azurerm_role_assignment.databricks_kv]
}

# ------------------------------------------- Lakehouse Federation (Azure SQL) ---
resource "databricks_connection" "azsql" {
  provider        = databricks.workspace
  name            = "${var.prefix}_azsql_erp"
  connection_type = "SQLSERVER"
  comment         = "Azure SQL ERP database (${azurerm_mssql_server.erp.fully_qualified_domain_name})"
  options = {
    host                   = azurerm_mssql_server.erp.fully_qualified_domain_name
    port                   = "1433"
    user                   = azurerm_mssql_server.erp.administrator_login
    password               = random_password.sql.result
    trustServerCertificate = "false"
  }
}

resource "databricks_catalog" "azsql_erp" {
  provider        = databricks.workspace
  name            = var.foreign_catalog_name
  connection_name = databricks_connection.azsql.name
  comment         = "Foreign catalog: live view of the Azure SQL 'erp' database"
  options = {
    database = azurerm_mssql_database.erp.name
  }
  force_destroy = true
}

# ---------------------------------- Hand-off to the Declarative Automation Bundle ---
resource "local_file" "bundle_overrides" {
  for_each = toset(var.bundle_targets)
  filename = "${path.module}/../../bundle/.databricks/bundle/${each.value}/variable-overrides.json"
  content = jsonencode({
    catalog            = databricks_catalog.c360.name
    schema             = databricks_schema.retail.name
    landing_volume     = "/Volumes/${databricks_catalog.c360.name}/${databricks_schema.retail.name}/${databricks_volume.landing.name}"
    foreign_catalog    = databricks_catalog.azsql_erp.name
    secret_scope       = databricks_secret_scope.kv.name
    eventhub_namespace = azurerm_eventhub_namespace.this.name
    eventhub_name      = azurerm_eventhub.app_events.name
  })
}
