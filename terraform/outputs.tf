output "postgresql_service_uri" {
  description = "URI de conexão completa (contém a senha)."
  value       = aiven_pg.pg.service_uri
  sensitive   = true
}

output "postgresql_host" {
  value = aiven_pg.pg.service_host
}

output "postgresql_port" {
  value = aiven_pg.pg.service_port
}
 
