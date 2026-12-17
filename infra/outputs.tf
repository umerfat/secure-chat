output "network" {
  value = google_compute_network.vpc.name
}

output "subnet" {
  value = "${google_compute_subnetwork.subnet.name} (${google_compute_subnetwork.subnet.ip_cidr_range}) in ${var.region}"
}

output "url" {
  value = "https://${local.domain}"
}

output "vm_public_ip" {
  description = "Empty while the VM is stopped."
  value       = try(google_compute_instance.chat.network_interface[0].access_config[0].nat_ip, "")
}

output "ssh_command" {
  value = "gcloud compute ssh ${google_compute_instance.chat.name} --zone=${var.zone} --project=${var.project_id} --tunnel-through-iap --account=umerfat@gmail.com"
}

output "stop_command" {
  value = "gcloud compute instances stop ${google_compute_instance.chat.name} --zone=${var.zone} --project=${var.project_id} --account=umerfat@gmail.com"
}

output "start_command" {
  value = "gcloud compute instances start ${google_compute_instance.chat.name} --zone=${var.zone} --project=${var.project_id} --account=umerfat@gmail.com"
}
