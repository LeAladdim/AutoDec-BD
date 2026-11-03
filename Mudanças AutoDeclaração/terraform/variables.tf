variable "aiven_api_token" {
  description = "Token pessoal da Aiven (Console > User information > Tokens)."
  type        = string
  sensitive   = true
}

variable "project_name" {
  description = "Nome do projeto na Aiven (canto superior esquerdo do console)."
  type        = string
}

variable "service_name" {
  description = "Nome do serviço PostgreSQL."
  type        = string
  default     = "tse-candidaturas-pg"
}

variable "plan" {
  description = "Plano do serviço. Confira o nome do plano gratuito no console da Aiven se o terraform plan reclamar."
  type        = string
  default     = "free-1-1gb"
}

variable "cloud_name" {
  description = "Nuvem/região. No plano gratuito a Aiven pode ignorar ou impor este valor."
  type        = string
  default     = "google-europe-west3"
}
