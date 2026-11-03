terraform {
  required_version = ">= 1.3"

  required_providers {
    aiven = {
      source  = "aiven/aiven"
      version = ">= 4.0.0, < 5.0.0"
    }
  }
}

provider "aiven" {
  api_token = var.aiven_api_token
}

# Banco relacional PostgreSQL no plano gratuito da Aiven (1 GB de disco)
resource "aiven_pg" "pg" {
  project      = var.project_name
  cloud_name   = var.cloud_name
  plan         = var.plan
  service_name = var.service_name
}
