# A private network for this app only. We turn off the automatic subnets so we
# control exactly which ranges exist.
resource "google_compute_network" "vpc" {
  name                    = "${var.name}-vpc"
  auto_create_subnetworks = false
}

resource "google_compute_subnetwork" "subnet" {
  name                     = "${var.name}-subnet"
  network                  = google_compute_network.vpc.id
  region                   = var.region
  ip_cidr_range            = var.subnet_cidr
  private_ip_google_access = true # VM can reach Google APIs without a public route
}

# GCP blocks all inbound traffic by default. These rules open only what we need,
# and only for VMs carrying the matching network tag.

# Public web traffic: HTTP (80, certificate checks + redirect) and HTTPS (443).
resource "google_compute_firewall" "allow_web" {
  name          = "${var.name}-allow-web"
  network       = google_compute_network.vpc.id
  direction     = "INGRESS"
  source_ranges = ["0.0.0.0/0"]
  target_tags   = ["chat-web"]

  allow {
    protocol = "tcp"
    ports    = ["80", "443"]
  }
}

# Admin SSH, only from Google's Identity-Aware Proxy range. Port 22 is never open to the internet.
resource "google_compute_firewall" "allow_iap_ssh" {
  name          = "${var.name}-allow-iap-ssh"
  network       = google_compute_network.vpc.id
  direction     = "INGRESS"
  source_ranges = ["35.235.240.0/20"]
  target_tags   = ["chat-ssh"]

  allow {
    protocol = "tcp"
    ports    = ["22"]
  }
}
