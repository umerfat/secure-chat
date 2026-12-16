output "network" {
  value = google_compute_network.vpc.name
}

output "subnet" {
  value = "${google_compute_subnetwork.subnet.name} (${google_compute_subnetwork.subnet.ip_cidr_range}) in ${var.region}"
}
