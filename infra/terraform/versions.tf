terraform {
  required_version = ">= 1.6"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.20"
    }
    azuread = {
      source  = "hashicorp/azuread"
      version = "~> 3.0"
    }
    databricks = {
      source  = "databricks/databricks"
      version = ">= 1.90.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
    http = {
      source  = "hashicorp/http"
      version = "~> 3.4"
    }
    local = {
      source  = "hashicorp/local"
      version = "~> 2.5"
    }
    time = {
      source  = "hashicorp/time"
      version = "~> 0.12"
    }
  }
}

provider "azurerm" {
  subscription_id = var.subscription_id
  # Storage containers are created with Entra ID (no shared keys on the account).
  storage_use_azuread = true
  features {
    key_vault {
      purge_soft_delete_on_destroy = true
    }
    resource_group {
      prevent_deletion_if_contains_resources = false
    }
  }
}

provider "azuread" {}

# Workspace-level provider. Uses your `az login` session (Entra ID token), which
# is also what an Azure Key Vault-backed secret scope requires.
provider "databricks" {
  alias           = "workspace"
  host            = var.databricks_host
  auth_type       = "azure-cli"
  azure_tenant_id = var.azure_tenant_id
}

# Account-level provider. Only used when enable_serverless_private_endpoint = true
# (NCC + private endpoint to Azure SQL for serverless compute).
provider "databricks" {
  alias           = "account"
  host            = "https://accounts.azuredatabricks.net"
  account_id      = var.databricks_account_id
  auth_type       = "azure-cli"
  azure_tenant_id = var.azure_tenant_id # the account's Entra tenant (must match the token issuer)
}
