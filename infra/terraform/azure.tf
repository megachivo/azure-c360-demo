###############################################################################
# Azure side of the demo
#   - ADLS Gen2      : landing zone (raw CRM files) + UC managed storage
#   - Access Connector (managed identity) : how Unity Catalog reaches ADLS
#   - Event Hubs     : app clickstream, consumed through the Kafka endpoint
#   - Azure SQL DB   : ERP "orders" system, queried through Lakehouse Federation
#   - Key Vault      : backs the Databricks secret scope (EH + SQL credentials)
###############################################################################

data "azurerm_client_config" "current" {}

data "http" "my_ip" {
  count = var.client_ip == "" ? 1 : 0
  url   = "https://api.ipify.org"
}

resource "random_string" "suffix" {
  length  = 5
  upper   = false
  special = false
  numeric = true
}

locals {
  suffix    = random_string.suffix.result
  client_ip = var.client_ip != "" ? var.client_ip : chomp(data.http.my_ip[0].response_body)
  tags = {
    owner   = var.owner
    project = "azure-c360-demo"
  }
  # The first-party "AzureDatabricks" application. Key Vault-backed secret
  # scopes read secrets as this identity.
  azure_databricks_app_id = "2ff814a6-3304-4ab8-85cb-cd0e6f879c1d"
}

resource "azurerm_resource_group" "this" {
  name     = "rg-${var.prefix}-${local.suffix}"
  location = var.location
  tags     = local.tags
}

# ---------------------------------------------------------------- ADLS Gen2 ---
resource "azurerm_storage_account" "adls" {
  name                            = "${var.prefix}adls${local.suffix}"
  resource_group_name             = azurerm_resource_group.this.name
  location                        = azurerm_resource_group.this.location
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  account_kind                    = "StorageV2"
  is_hns_enabled                  = true # hierarchical namespace = ADLS Gen2
  min_tls_version                 = "TLS1_2"
  allow_nested_items_to_be_public = false
  shared_access_key_enabled       = false # Entra ID only
  tags                            = local.tags
}

# Raw files that "arrive" from source systems (CRM exports, simulator staging).
resource "azurerm_storage_container" "landing" {
  name                  = "landing"
  storage_account_id    = azurerm_storage_account.adls.id
  container_access_type = "private"
}

# Unity Catalog managed storage for the c360 catalog (bronze/silver/gold Delta).
resource "azurerm_storage_container" "lakehouse" {
  name                  = "lakehouse"
  storage_account_id    = azurerm_storage_account.adls.id
  container_access_type = "private"
}

# ------------------------------------------------------- Access Connector ---
resource "azurerm_databricks_access_connector" "this" {
  name                = "ac-${var.prefix}-${local.suffix}"
  resource_group_name = azurerm_resource_group.this.name
  location            = azurerm_resource_group.this.location
  identity {
    type = "SystemAssigned"
  }
  tags = local.tags
}

# Data access for Unity Catalog.
resource "azurerm_role_assignment" "ac_blob" {
  scope                = azurerm_storage_account.adls.id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = azurerm_databricks_access_connector.this.identity[0].principal_id
}

# Managed file events (Auto Loader file notifications without you creating
# Event Grid / queues by hand): Databricks provisions an Event Grid
# subscription + storage queue using the connector's identity.
resource "azurerm_role_assignment" "ac_queue" {
  scope                = azurerm_storage_account.adls.id
  role_definition_name = "Storage Queue Data Contributor"
  principal_id         = azurerm_databricks_access_connector.this.identity[0].principal_id
}

resource "azurerm_role_assignment" "ac_account_contrib" {
  scope                = azurerm_storage_account.adls.id
  role_definition_name = "Storage Account Contributor"
  principal_id         = azurerm_databricks_access_connector.this.identity[0].principal_id
}

resource "azurerm_role_assignment" "ac_eventgrid" {
  scope                = azurerm_resource_group.this.id
  role_definition_name = "EventGrid EventSubscription Contributor"
  principal_id         = azurerm_databricks_access_connector.this.identity[0].principal_id
}

# You (the presenter) can upload demo files with `az storage ... --auth-mode login`.
resource "azurerm_role_assignment" "me_blob" {
  scope                = azurerm_storage_account.adls.id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = data.azurerm_client_config.current.object_id
}

# --------------------------------------------------------------- Event Hubs ---
resource "azurerm_eventhub_namespace" "this" {
  name                = "evhns-${var.prefix}-${local.suffix}"
  resource_group_name = azurerm_resource_group.this.name
  location            = azurerm_resource_group.this.location
  sku                 = "Standard" # Standard+ exposes the Kafka endpoint (9093)
  capacity            = 1
  minimum_tls_version = "1.2"
  tags                = local.tags
}

resource "azurerm_eventhub" "app_events" {
  name              = "app-events"
  namespace_id      = azurerm_eventhub_namespace.this.id
  partition_count   = 2
  message_retention = 1
}

# Send + Listen so the same secret works for the simulator and the pipeline.
resource "azurerm_eventhub_authorization_rule" "databricks" {
  name                = "databricks"
  namespace_name      = azurerm_eventhub_namespace.this.name
  eventhub_name       = azurerm_eventhub.app_events.name
  resource_group_name = azurerm_resource_group.this.name
  listen              = true
  send                = true
  manage              = false
}

# ------------------------------------------------------------- Azure SQL DB ---
resource "random_password" "sql" {
  length           = 24
  special          = true
  override_special = "!#%*-_+="
  min_lower        = 2
  min_upper        = 2
  min_numeric      = 2
  min_special      = 2
}

resource "azurerm_mssql_server" "erp" {
  name                          = "sql-${var.prefix}-${local.suffix}"
  resource_group_name           = azurerm_resource_group.this.name
  location                      = azurerm_resource_group.this.location
  version                       = "12.0"
  administrator_login           = "c360admin"
  administrator_login_password  = random_password.sql.result
  minimum_tls_version           = "1.2"
  public_network_access_enabled = true # laptop seeding only (IP-restricted below)

  azuread_administrator {
    login_username = "entra-admin"
    object_id      = data.azurerm_client_config.current.object_id
  }

  tags = local.tags
}

resource "azurerm_mssql_database" "erp" {
  name                 = "erp"
  server_id            = azurerm_mssql_server.erp.id
  sku_name             = "S0" # ~USD 15/month; destroy after the demo
  max_size_gb          = 2
  storage_account_type = "Local"
  tags                 = local.tags
}

# Only your current public IP (policy denies 0.0.0.0 "allow Azure services").
resource "azurerm_mssql_firewall_rule" "presenter" {
  name             = "presenter-ip"
  server_id        = azurerm_mssql_server.erp.id
  start_ip_address = local.client_ip
  end_ip_address   = local.client_ip
}

# ---------------------------------------------------------------- Key Vault ---
resource "azurerm_key_vault" "this" {
  name                       = "kv-${var.prefix}-${local.suffix}"
  resource_group_name        = azurerm_resource_group.this.name
  location                   = azurerm_resource_group.this.location
  tenant_id                  = data.azurerm_client_config.current.tenant_id
  sku_name                   = "standard"
  rbac_authorization_enabled = true
  purge_protection_enabled   = false
  soft_delete_retention_days = 7
  tags                       = local.tags
}

resource "azurerm_role_assignment" "me_kv" {
  scope                = azurerm_key_vault.this.id
  role_definition_name = "Key Vault Secrets Officer"
  principal_id         = data.azurerm_client_config.current.object_id
}

data "azuread_service_principal" "azure_databricks" {
  client_id = local.azure_databricks_app_id
}

resource "azurerm_role_assignment" "databricks_kv" {
  scope                = azurerm_key_vault.this.id
  role_definition_name = "Key Vault Secrets User"
  principal_id         = data.azuread_service_principal.azure_databricks.object_id
}

resource "azurerm_key_vault_secret" "eh_conn" {
  name         = "eventhub-connection-string"
  value        = azurerm_eventhub_authorization_rule.databricks.primary_connection_string
  key_vault_id = azurerm_key_vault.this.id
  depends_on   = [azurerm_role_assignment.me_kv]
}

resource "azurerm_key_vault_secret" "sql_user" {
  name         = "sql-user"
  value        = azurerm_mssql_server.erp.administrator_login
  key_vault_id = azurerm_key_vault.this.id
  depends_on   = [azurerm_role_assignment.me_kv]
}

resource "azurerm_key_vault_secret" "sql_password" {
  name         = "sql-password"
  value        = random_password.sql.result
  key_vault_id = azurerm_key_vault.this.id
  depends_on   = [azurerm_role_assignment.me_kv]
}
