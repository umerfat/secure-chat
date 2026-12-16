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
