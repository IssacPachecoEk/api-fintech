output "namespace" {
  description = "Kubernetes namespace containing the API."
  value       = var.namespace
}

output "api_url" {
  description = "TLS endpoint exposed by the Kubernetes Ingress."
  value       = "https://${var.ingress_host}"
}
