variable "project_id" {
  description = "GCP project that holds everything."
  type        = string
  default     = "umer-secure-chat-a5rg69"
}

variable "region" {
  description = "Free-tier e2-micro regions: us-west1, us-central1, us-east1."
  type        = string
  default     = "us-central1"

  validation {
    condition     = contains(["us-west1", "us-central1", "us-east1"], var.region)
    error_message = "Use a free-tier region (us-west1, us-central1, us-east1), or relax this check on purpose."
  }
}

variable "name" {
  description = "Prefix for resource names."
  type        = string
  default     = "chat"
}

variable "subnet_cidr" {
  description = "Private address range of the subnet."
  type        = string
  default     = "10.10.0.0/24"
}

variable "zone" {
  description = "Zone for the VM (must be in var.region)."
  type        = string
  default     = "us-central1-a"
}

variable "vm_running" {
  description = "true = VM running (billed for its IPv4 address); false = stopped (no IP, no charge)."
  type        = bool
  default     = true
}

variable "duckdns_subdomain" {
  description = "DuckDNS subdomain, e.g. respectfullyyours for respectfullyyours.duckdns.org."
  type        = string
  default     = "respectfullyyours"
}

variable "app_repo" {
  description = "Public Git repo the VM clones the app from."
  type        = string
  default     = "https://github.com/umerfat/secure-chat.git"
}

variable "app_ref" {
  description = "Exact commit the VM runs. Change it and re-apply (then reboot the VM) to deploy new code."
  type        = string
  default     = "3dca7da89529700c31bbe8c647b0c4ef01fb25f7"

  validation {
    condition     = can(regex("^[0-9a-f]{40}$", var.app_ref))
    error_message = "app_ref must be a full 40-character commit SHA."
  }
}

variable "users_secret_id" {
  description = "Secret Manager secret holding users.json (created by hand, outside Terraform)."
  type        = string
  default     = "chat-users-json"
}

variable "duckdns_secret_id" {
  description = "Secret Manager secret holding the DuckDNS token (created by hand, outside Terraform)."
  type        = string
  default     = "chat-duckdns-token"
}
