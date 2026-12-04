variable "subscription_id" {
  description = "Azure subscription that hosts the demo's Azure resources (storage, Event Hubs, SQL, Key Vault)."
  type        = string
}

variable "location" {
  description = "Azure region. Keep it the same as the Databricks workspace region."
  type        = string
  default     = "westus2"
}

variable "prefix" {
  description = "Short lowercase prefix for resource names (3-10 chars, letters/digits)."
  type        = string
  default     = "c360az"

  validation {
    condition     = can(regex("^[a-z][a-z0-9]{2,9}$", var.prefix))
    error_message = "prefix must be 3-10 lowercase letters/digits and start with a letter."
  }
}

variable "owner" {
  description = "Value for the mandatory 'owner' tag (your email)."
  type        = string
}

variable "azure_tenant_id" {
  description = "Entra ID tenant of the subscription / Databricks account (pins the az CLI token issuer)."
  type        = string
}

variable "databricks_host" {
  description = "Azure Databricks workspace URL, e.g. https://adb-123.4.azuredatabricks.net"
  type        = string
}

variable "databricks_workspace_id" {
  description = "Numeric workspace ID (the number after adb- in the URL). Needed only for the NCC binding."
  type        = string
  default     = ""
}

variable "databricks_account_id" {
  description = "Databricks account ID. Needed only when enable_serverless_private_endpoint = true."
  type        = string
  default     = ""
}

variable "enable_serverless_private_endpoint" {
  description = <<-EOT
    Create a Network Connectivity Configuration (NCC) with a private endpoint to the
    Azure SQL server and bind it to the workspace, so serverless compute (pipelines,
    SQL warehouses, notebooks) can reach Azure SQL privately. Requires account admin.
    WARNING: binding replaces any NCC already bound to the workspace.
  EOT
  type        = bool
  default     = true
}

variable "existing_ncc_id" {
  description = "Reuse an existing NCC instead of creating one (leave empty to create)."
  type        = string
  default     = ""
}

variable "catalog_name" {
  description = "Unity Catalog catalog for the demo (managed storage lives in your ADLS account)."
  type        = string
  default     = "c360_azure"
}

variable "schema_name" {
  description = "Schema for the C360 tables."
  type        = string
  default     = "retail"
}

variable "foreign_catalog_name" {
  description = "Lakehouse Federation catalog that mirrors the Azure SQL ERP database."
  type        = string
  default     = "azsql_erp"
}

variable "secret_scope_name" {
  description = "Azure Key Vault-backed secret scope name."
  type        = string
  default     = "c360-kv"
}

variable "client_ip" {
  description = "Public IP allowed through the Azure SQL firewall for seeding from your laptop. Auto-detected if empty."
  type        = string
  default     = ""
}

variable "bundle_targets" {
  description = "DAB targets that receive the generated variable-overrides.json."
  type        = list(string)
  default     = ["dev", "classic"]
}
