###############################################################################
# Serverless -> Azure SQL over Private Link
#
# Serverless compute runs in the Databricks-managed network, and the sandbox
# policy forbids the 0.0.0.0 "Allow Azure services" firewall rule. Instead we
# use a Network Connectivity Configuration (NCC): Databricks creates a private
# endpoint to the SQL server, we approve it on the Azure side, and serverless
# pipelines / SQL warehouses / notebooks reach Azure SQL privately.
###############################################################################

locals {
  create_ncc = var.enable_serverless_private_endpoint && var.existing_ncc_id == ""
  ncc_id = !var.enable_serverless_private_endpoint ? "" : (
    var.existing_ncc_id != "" ? var.existing_ncc_id : databricks_mws_network_connectivity_config.this[0].network_connectivity_config_id
  )
}

resource "databricks_mws_network_connectivity_config" "this" {
  count    = local.create_ncc ? 1 : 0
  provider = databricks.account
  name     = "ncc-${var.prefix}-${local.suffix}"
  region   = var.location
}

resource "databricks_mws_ncc_private_endpoint_rule" "azsql" {
  count                          = var.enable_serverless_private_endpoint ? 1 : 0
  provider                       = databricks.account
  network_connectivity_config_id = local.ncc_id
  resource_id                    = azurerm_mssql_server.erp.id
  group_id                       = "sqlServer"
}

# Approve the pending private endpoint connection on the SQL server.
resource "terraform_data" "approve_sql_pe" {
  count            = var.enable_serverless_private_endpoint ? 1 : 0
  triggers_replace = [databricks_mws_ncc_private_endpoint_rule.azsql[0].rule_id]

  provisioner "local-exec" {
    interpreter = ["/bin/bash", "-c"]
    command     = "${path.module}/../../scripts/approve_private_endpoints.sh '${azurerm_mssql_server.erp.id}'"
  }
}

resource "databricks_mws_ncc_binding" "this" {
  count                          = var.enable_serverless_private_endpoint ? 1 : 0
  provider                       = databricks.account
  network_connectivity_config_id = local.ncc_id
  workspace_id                   = var.databricks_workspace_id
}
