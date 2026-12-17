locals {
  domain = "${var.duckdns_subdomain}.duckdns.org"
}

resource "google_compute_instance" "chat" {
  name         = "${var.name}-vm"
  machine_type = "e2-micro" # free-tier machine in us-central1
  zone         = var.zone
  tags         = ["chat-web", "chat-ssh"] # matched by the firewall rules

  desired_status            = var.vm_running ? "RUNNING" : "TERMINATED"
  allow_stopping_for_update = true

  boot_disk {
    initialize_params {
      image = "debian-cloud/debian-13"
      size  = 10
      type  = "pd-standard" # the free-tier disk type; the default (balanced) is not free
    }
  }

  network_interface {
    subnetwork = google_compute_subnetwork.subnet.id
    access_config {} # ephemeral public IPv4: billed only while the VM is running
  }

  service_account {
    email  = google_service_account.vm.email
    scopes = ["cloud-platform"] # real access is limited by IAM, not by scopes
  }

  shielded_instance_config {
    enable_secure_boot          = true
    enable_vtpm                 = true
    enable_integrity_monitoring = true
  }

  metadata = {
    enable-oslogin = "TRUE" # SSH access is tied to your Google identity
    startup-script = templatefile("${path.module}/startup.sh.tftpl", {
      project_id     = var.project_id
      domain         = local.domain
      subdomain      = var.duckdns_subdomain
      app_repo       = var.app_repo
      app_ref        = var.app_ref
      users_secret   = var.users_secret_id
      duckdns_secret = var.duckdns_secret_id
    })
  }

  labels = {
    app = "secure-chat"
  }

  depends_on = [
    google_secret_manager_secret_iam_member.users,
    google_secret_manager_secret_iam_member.duckdns,
  ]

  lifecycle {
    # A newer "debian-13" image must not force the VM to be rebuilt.
    ignore_changes = [boot_disk[0].initialize_params[0].image]
  }
}
