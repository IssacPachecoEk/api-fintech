variable "aws_region" {
  description = "AWS region containing the existing EKS cluster."
  type        = string

  validation {
    condition     = can(regex("^[a-z]{2}(-gov)?-[a-z]+-[0-9]$", var.aws_region))
    error_message = "aws_region must be a valid AWS region identifier."
  }
}

variable "eks_cluster_name" {
  description = "Name of the existing Amazon EKS cluster."
  type        = string

  validation {
    condition     = can(regex("^[0-9A-Za-z][0-9A-Za-z_-]{0,99}$", var.eks_cluster_name))
    error_message = "eks_cluster_name must be a valid EKS cluster name."
  }
}

variable "environment" {
  description = "Deployment environment used for AWS default tags."
  type        = string
  default     = "production"

  validation {
    condition     = contains(["development", "staging", "production"], var.environment)
    error_message = "environment must be development, staging, or production."
  }
}

variable "namespace" {
  description = "Namespace that owns the API resources."
  type        = string
  default     = "fintech-transactions"

  validation {
    condition     = can(regex("^[a-z0-9]([-a-z0-9]*[a-z0-9])?$", var.namespace))
    error_message = "namespace must be a valid DNS label."
  }
}

variable "api_image" {
  description = "Immutable API image reference, including its sha256 digest."
  type        = string

  validation {
    condition = (
      can(regex("@sha256:[0-9a-fA-F]{64}$", var.api_image)) &&
      !can(regex("@sha256:0{64}$", var.api_image))
    )
    error_message = "api_image must be pinned by a non-placeholder sha256 digest."
  }
}

variable "replicas" {
  description = "Number of API replicas."
  type        = number
  default     = 2

  validation {
    condition     = var.replicas >= 2 && var.replicas <= 20 && floor(var.replicas) == var.replicas
    error_message = "replicas must be an integer between 2 and 20."
  }
}

variable "worker_count" {
  description = "Uvicorn workers per pod."
  type        = number
  default     = 2

  validation {
    condition     = var.worker_count >= 1 && var.worker_count <= 8 && floor(var.worker_count) == var.worker_count
    error_message = "worker_count must be an integer between 1 and 8."
  }
}

variable "secret_token" {
  description = "Bearer token accepted by every API endpoint."
  type        = string
  sensitive   = true

  validation {
    condition = (
      length(var.secret_token) >= 32 &&
      length(var.secret_token) <= 256 &&
      can(regex("^[!-~]+$", var.secret_token))
    )
    error_message = "secret_token must contain 32-256 non-whitespace ASCII characters."
  }
}

variable "database_url" {
  description = "SQLAlchemy PostgreSQL URL supplied to the API."
  type        = string
  sensitive   = true

  validation {
    condition     = startswith(var.database_url, "postgresql+psycopg://")
    error_message = "database_url must use the postgresql+psycopg scheme."
  }
}

variable "redis_url" {
  description = "Redis URL supplied to the API."
  type        = string
  sensitive   = true

  validation {
    condition     = startswith(var.redis_url, "redis://") || startswith(var.redis_url, "rediss://")
    error_message = "redis_url must use redis:// or rediss://."
  }
}

variable "provider_base_url" {
  description = "External transaction provider base URL."
  type        = string
  sensitive   = true

  validation {
    condition     = startswith(var.provider_base_url, "https://")
    error_message = "provider_base_url must use HTTPS."
  }
}

variable "ingress_host" {
  description = "Public DNS hostname for the API."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9]([-.a-z0-9]*[a-z0-9])?$", var.ingress_host))
    error_message = "ingress_host must be a valid lowercase DNS hostname."
  }
}

variable "ingress_class_name" {
  description = "Installed Kubernetes IngressClass."
  type        = string
  default     = "nginx"
}

variable "ingress_namespace" {
  description = "Namespace containing the ingress controller allowed by NetworkPolicy."
  type        = string
  default     = "ingress-nginx"
}

variable "tls_secret_name" {
  description = "Pre-created TLS Secret consumed by the Ingress."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9]([-a-z0-9]*[a-z0-9])?$", var.tls_secret_name))
    error_message = "tls_secret_name must be a valid DNS label."
  }
}

variable "cache_ttl_seconds" {
  description = "GET cache duration."
  type        = number
  default     = 7200

  validation {
    condition     = var.cache_ttl_seconds == 7200
    error_message = "cache_ttl_seconds must remain 7200 seconds."
  }
}

variable "provider_timeout_seconds" {
  description = "External provider timeout."
  type        = number
  default     = 3

  validation {
    condition     = var.provider_timeout_seconds >= 1 && var.provider_timeout_seconds <= 30
    error_message = "provider_timeout_seconds must be between 1 and 30."
  }
}

variable "max_request_body_bytes" {
  description = "Maximum inbound request body size."
  type        = number
  default     = 16384

  validation {
    condition     = var.max_request_body_bytes >= 1024 && var.max_request_body_bytes <= 1048576
    error_message = "max_request_body_bytes must be between 1 KiB and 1 MiB."
  }
}
