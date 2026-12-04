output "resource_group" {
  value = azurerm_resource_group.this.name
}

output "storage_account" {
  value = azurerm_storage_account.adls.name
}

output "landing_url" {
  value = local.landing_url
}

output "access_connector_id" {
  value = azurerm_databricks_access_connector.this.id
}

output "eventhub_namespace" {
  value = azurerm_eventhub_namespace.this.name
}

output "eventhub_name" {
  value = azurerm_eventhub.app_events.name
}

output "sql_server_fqdn" {
  value = azurerm_mssql_server.erp.fully_qualified_domain_name
}

output "sql_database" {
  value = azurerm_mssql_database.erp.name
}

output "sql_admin_user" {
  value = azurerm_mssql_server.erp.administrator_login
}

output "key_vault_name" {
  value = azurerm_key_vault.this.name
}

output "catalog" {
  value = databricks_catalog.c360.name
}

output "landing_volume" {
  value = "/Volumes/${databricks_catalog.c360.name}/${databricks_schema.retail.name}/${databricks_volume.landing.name}"
}

output "foreign_catalog" {
  value = databricks_catalog.azsql_erp.name
}

output "secret_scope" {
  value = databricks_secret_scope.kv.name
}

output "ncc_id" {
  value = local.ncc_id
}
