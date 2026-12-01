variable "aiven_api_token" {
  description = "Token pessoal."
  type        = string
  sensitive   = true
}

variable "project_name" {
  description = "Nome do projeto."
  type        = string
}

variable "service_name" {
  description = "Nome do PostgreSQL."
  type        = string
  default     = "tse-candidaturas-pg"
}

variable "plan" {
  description = "Plano do serviço."
  type        = string
  default     = "free-1-1gb"
}

variable "cloud_name" {
  description = "Nuvem/região."
  type        = string
  default     = "do-nyc"
}
