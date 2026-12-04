###############################################################################
# Classic compute -> Azure SQL over Private Link (optional)
#
# For VNet-injected workspaces: a private endpoint for the SQL server in the
# workspace VNet, plus the privatelink.database.windows.net zone linked to it.
# Classic clusters / classic pipelines then reach Azure SQL on a 10.x address.
# Use it when serverless + NCC isn't an option (no account admin) or as a
# second path. Only adds resources in this demo's RG plus one NIC in the PE subnet.
###############################################################################

variable "workspace_vnet_id" {
  description = "Resource ID of the workspace's injected VNet (enables the classic private endpoint when set)."
  type        = string
  default     = ""
}

variable "workspace_private_endpoint_subnet_id" {
  description = "Subnet in the workspace VNet for private endpoints."
  type        = string
  default     = ""
}

locals {
  classic_pe = var.workspace_vnet_id != "" && var.workspace_private_endpoint_subnet_id != ""
}

resource "azurerm_private_dns_zone" "sql" {
  count               = local.classic_pe ? 1 : 0
  name                = "privatelink.database.windows.net"
  resource_group_name = azurerm_resource_group.this.name
  tags                = local.tags
}

resource "azurerm_private_dns_zone_virtual_network_link" "sql" {
  count                 = local.classic_pe ? 1 : 0
  name                  = "link-workspace-vnet"
  resource_group_name   = azurerm_resource_group.this.name
  private_dns_zone_name = azurerm_private_dns_zone.sql[0].name
  virtual_network_id    = var.workspace_vnet_id
  tags                  = local.tags
}

resource "azurerm_private_endpoint" "sql" {
  count               = local.classic_pe ? 1 : 0
  name                = "pe-${azurerm_mssql_server.erp.name}"
  resource_group_name = azurerm_resource_group.this.name
  location            = azurerm_resource_group.this.location
  subnet_id           = var.workspace_private_endpoint_subnet_id

  private_service_connection {
    name                           = "psc-${azurerm_mssql_server.erp.name}"
    private_connection_resource_id = azurerm_mssql_server.erp.id
    subresource_names              = ["sqlServer"]
    is_manual_connection           = false
  }

  private_dns_zone_group {
    name                 = "sql"
    private_dns_zone_ids = [azurerm_private_dns_zone.sql[0].id]
  }

  tags = local.tags
  # The NCC approval script runs first and only approves Pending connections;
  # this one is auto-approved (same subscription, owner rights).
  depends_on = [terraform_data.approve_sql_pe]
}
