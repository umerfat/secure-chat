terraform {
  required_version = ">= 1.9"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 7.0"
    }
  }

  # State lives in the bucket created during bootstrap (versioned, private).
  backend "gcs" {
    bucket = "umer-secure-chat-a5rg69-tfstate"
    prefix = "secure-chat"
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}
