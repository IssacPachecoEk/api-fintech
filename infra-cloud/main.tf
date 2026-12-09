locals {
  template_variables = {
    namespace         = var.namespace
    replicas          = var.replicas
    worker_count      = var.worker_count
    ingress_host      = var.ingress_host
    ingress_class     = var.ingress_class_name
    ingress_namespace = var.ingress_namespace
    tls_secret_name   = var.tls_secret_name
  }

  namespace_manifest       = yamldecode(templatefile("${path.module}/kubernetes/namespace.yaml", local.template_variables))
  service_account_manifest = yamldecode(templatefile("${path.module}/kubernetes/service-account.yaml", local.template_variables))
  deployment_template      = yamldecode(templatefile("${path.module}/kubernetes/deployment.yaml", local.template_variables))
  deployment_manifest = merge(local.deployment_template, {
    spec = merge(local.deployment_template.spec, {
      template = merge(local.deployment_template.spec.template, {
        spec = merge(local.deployment_template.spec.template.spec, {
          containers = [
            merge(local.deployment_template.spec.template.spec.containers[0], {
              image = var.api_image
            })
          ]
        })
      })
    })
  })
  service_manifest        = yamldecode(templatefile("${path.module}/kubernetes/service.yaml", local.template_variables))
  ingress_manifest        = yamldecode(templatefile("${path.module}/kubernetes/ingress.yaml", local.template_variables))
  network_policy_manifest = yamldecode(templatefile("${path.module}/kubernetes/network-policy.yaml", local.template_variables))
  disruption_budget       = yamldecode(templatefile("${path.module}/kubernetes/pod-disruption-budget.yaml", local.template_variables))
}

resource "kubernetes_manifest" "namespace" {
  manifest = local.namespace_manifest
}

resource "kubernetes_manifest" "service_account" {
  manifest   = local.service_account_manifest
  depends_on = [kubernetes_manifest.namespace]
}

resource "kubernetes_secret_v1" "runtime" {
  metadata {
    name      = "transactions-api-secrets"
    namespace = var.namespace
    labels = {
      "app.kubernetes.io/name"       = "transactions-api"
      "app.kubernetes.io/managed-by" = "terraform"
    }
  }

  data = {
    SECRET_TOKEN             = var.secret_token
    DATABASE_URL             = var.database_url
    REDIS_URL                = var.redis_url
    PROVIDER_BASE_URL        = var.provider_base_url
    CACHE_TTL_SECONDS        = tostring(var.cache_ttl_seconds)
    PROVIDER_TIMEOUT_SECONDS = tostring(var.provider_timeout_seconds)
    MAX_REQUEST_BODY_BYTES   = tostring(var.max_request_body_bytes)
    ALLOWED_HOSTS            = jsonencode(["localhost", "127.0.0.1", "api", var.ingress_host])
  }

  type       = "Opaque"
  depends_on = [kubernetes_manifest.namespace]
}

resource "kubernetes_manifest" "deployment" {
  manifest = local.deployment_manifest
  depends_on = [
    kubernetes_manifest.service_account,
    kubernetes_secret_v1.runtime,
  ]
}

resource "kubernetes_manifest" "service" {
  manifest   = local.service_manifest
  depends_on = [kubernetes_manifest.deployment]
}

resource "kubernetes_manifest" "network_policy" {
  manifest   = local.network_policy_manifest
  depends_on = [kubernetes_manifest.namespace]
}

resource "kubernetes_manifest" "disruption_budget" {
  manifest   = local.disruption_budget
  depends_on = [kubernetes_manifest.deployment]
}

resource "kubernetes_manifest" "ingress" {
  manifest   = local.ingress_manifest
  depends_on = [kubernetes_manifest.service]
}
