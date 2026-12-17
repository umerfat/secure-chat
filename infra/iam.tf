# The secrets are created BY HAND (gcloud) and live outside Terraform, so
# `terraform destroy` never deletes them. Terraform only reads their names
# and grants the VM permission to read them.
data "google_secret_manager_secret" "users" {
  secret_id = var.users_secret_id
}

data "google_secret_manager_secret" "duckdns" {
  secret_id = var.duckdns_secret_id
}

# The VM runs as its own identity with no project-wide permissions.
resource "google_service_account" "vm" {
  account_id   = "${var.name}-vm"
  display_name = "secure-chat VM"
}

resource "google_secret_manager_secret_iam_member" "users" {
  secret_id = data.google_secret_manager_secret.users.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.vm.email}"
}

resource "google_secret_manager_secret_iam_member" "duckdns" {
  secret_id = data.google_secret_manager_secret.duckdns.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.vm.email}"
}
