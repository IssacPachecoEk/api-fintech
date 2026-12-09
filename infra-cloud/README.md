# Infraestructura AWS

Terraform despliega la API sobre un clúster **Amazon EKS existente**. GitHub Actions obtiene credenciales temporales de AWS mediante OIDC; no utiliza access keys permanentes ni kubeconfig almacenado como Secret.

Este módulo no crea la VPC, el clúster EKS, RDS ni ElastiCache. Esos componentes necesitan decisiones específicas de cuenta, CIDR, regiones, costos, respaldo y alta disponibilidad.

## Arquitectura asumida

- Amazon EKS existente con un Access Entry/RBAC para el rol de despliegue.
- NGINX Ingress Controller y Secret TLS existentes en EKS.
- Imagen de la API publicada en Amazon ECR y fijada por digest `sha256`.
- Amazon RDS for PostgreSQL accesible desde los pods mediante red privada y TLS.
- Amazon ElastiCache for Redis accesible mediante red privada y TLS.
- Proveedor externo disponible mediante HTTPS.
- Bucket S3 de estado existente, con versionado, bloqueo público y cifrado mediante una clave KMS administrada por el cliente.

## Contenido

```text
infra-cloud/
├── kubernetes/
│   ├── deployment.yaml
│   ├── ingress.yaml
│   ├── namespace.yaml
│   ├── network-policy.yaml
│   ├── pod-disruption-budget.yaml
│   ├── service-account.yaml
│   └── service.yaml
├── .terraform.lock.hcl
├── main.tf
├── outputs.tf
├── providers.tf
├── terraform.tfvars.example
├── variables.tf
└── versions.tf
```

Los YAML contienen interpolaciones de `templatefile`; Terraform los procesa antes de enviarlos al API de EKS. No deben aplicarse directamente con `kubectl apply`.

## Estado Terraform

El backend S3 usa cifrado KMS y locking nativo mediante `use_lockfile`. El bucket y la clave KMS se crean fuera de este módulo para evitar el problema de bootstrap del propio estado.

El rol OIDC necesita, como mínimo, acceso limitado al bucket/key del estado, uso de la clave KMS y `eks:DescribeCluster`. Además debe estar asociado al clúster mediante EKS Access Entry y RBAC restringido a los recursos administrados por este módulo.

Terraform conserva valores sensibles en su estado. El bucket debe tener versionado, cifrado KMS, bloqueo de acceso público, logging/auditoría y política que deniegue transporte sin TLS.

## Controles de seguridad Kubernetes

- Imagen ECR obligatoriamente fijada por digest.
- Pods sin privilegios, sin capacidades Linux y con filesystem raíz de solo lectura.
- UID/GID no root, seccomp `RuntimeDefault` y ServiceAccount sin token montado.
- Requests y límites de CPU, memoria y almacenamiento efímero.
- Secrets montados como archivos de solo lectura, no declarados como variables Kubernetes.
- Probes autenticados que leen `SECRET_TOKEN` desde el volumen montado.
- Migraciones Alembic protegidas por un advisory lock de PostgreSQL antes de iniciar Uvicorn.
- Ingress exclusivamente TLS y límite de cuerpo de 16 KiB.
- NetworkPolicy que solo permite entrada desde el namespace del Ingress Controller.
- Pod Security Standards `restricted` en el namespace.
- Dos réplicas como mínimo, rolling updates sin indisponibilidad y PodDisruptionBudget.

## Variables sensibles

Definir mediante variables de entorno, nunca en archivos versionados:

```bash
export TF_VAR_secret_token="$SECRET_TOKEN"
export TF_VAR_database_url='postgresql+psycopg://...rds.amazonaws.com:5432/transactions?sslmode=verify-full'
export TF_VAR_redis_url='rediss://...cache.amazonaws.com:6379/0'
export TF_VAR_provider_base_url='https://provider.example.com'
```

Variables no sensibles de ejemplo:

```bash
cp terraform.tfvars.example terraform.tfvars
```

`terraform.tfvars` está ignorado por Git. El digest de ejemplo es deliberadamente inválido para impedir un despliegue accidental.

## Ejecución local

Se necesita una identidad AWS con permisos sobre el backend S3/KMS y el EKS Access Entry correspondiente:

```bash
export AWS_PROFILE=fintech-production
export AWS_REGION=us-east-1

terraform init \
  -backend-config="bucket=my-terraform-state" \
  -backend-config="key=fintech-transactions/terraform.tfstate" \
  -backend-config="region=us-east-1" \
  -backend-config="kms_key_id=arn:aws:kms:us-east-1:123456789012:key/uuid"
terraform fmt -check -recursive
terraform validate
terraform plan
terraform apply
```

## GitHub Actions con AWS OIDC

El workflow `.github/workflows/ci-terraform.yml` requiere estos Secrets en el environment `production`:

| Secret | Uso |
|---|---|
| `SECRET_TOKEN` | Token Bearer de la API |
| `DATABASE_URL` | Endpoint privado de Amazon RDS con TLS |
| `REDIS_URL` | Endpoint de ElastiCache; se recomienda `rediss://` |
| `PROVIDER_BASE_URL` | Proveedor externo HTTPS |

Variables requeridas en `production`:

| Variable | Ejemplo |
|---|---|
| `AWS_ACCOUNT_ID` | `123456789012` |
| `AWS_REGION` | `us-east-1` |
| `AWS_ROLE_ARN` | `arn:aws:iam::123456789012:role/github-fintech-terraform` |
| `EKS_CLUSTER_NAME` | `fintech-production` |
| `TF_STATE_BUCKET` | `company-terraform-state` |
| `TF_STATE_KEY` | `fintech-transactions/terraform.tfstate` |
| `TF_STATE_KMS_KEY_ARN` | `arn:aws:kms:...:key/...` |
| `API_IMAGE` | `123456789012.dkr.ecr.us-east-1.amazonaws.com/app@sha256:...` |
| `INGRESS_HOST` | `transactions.example.com` |
| `TLS_SECRET_NAME` | `transactions-api-tls` |
| `INGRESS_CLASS_NAME` | `nginx` |
| `INGRESS_NAMESPACE` | `ingress-nginx` |
| `K8S_NAMESPACE` | `fintech-transactions` |

La trust policy del rol debe restringir el claim `sub` exactamente a `repo:<owner>/<repo>:environment:production` y el claim `aud` a `sts.amazonaws.com`. No deben configurarse `AWS_ACCESS_KEY_ID` ni `AWS_SECRET_ACCESS_KEY` en GitHub.

En **Settings → Environments → production** se deben configurar obligatoriamente:

- `Required reviewers`, para que Plan y Apply no accedan a credenciales AWS sin aprobación.
- `Deployment branches and tags` limitado a la branch `main`; esta regla aplica la restricción de branch que no forma parte del `sub` cuando se usa un environment.
- Los Secrets y variables AWS enumerados arriba.

Sin esas reglas externas, GitHub no garantiza aprobación ni restricción de branch aunque el workflow declare `environment: production`.

Flujo de despliegue:

1. Pull request: pruebas, Ruff, Checkov, formato y validación Terraform sin credenciales AWS.
2. Push a `main`: después de la aprobación de `production`, asume el rol por OIDC y genera un plan, sin aplicar.
3. `workflow_dispatch` desde `main`: genera un plan nuevo y requiere las aprobaciones del environment antes de aplicar.

El workflow nunca aplica automáticamente en un push.

Versiones contrastadas con las publicaciones oficiales de [Terraform](https://github.com/hashicorp/terraform/releases), el [provider AWS](https://registry.terraform.io/providers/hashicorp/aws/latest), el [provider Kubernetes](https://registry.terraform.io/providers/hashicorp/kubernetes/latest), [GitHub OIDC para AWS](https://github.com/aws-actions/configure-aws-credentials) y [Checkov](https://pypi.org/project/checkov/). El contenido de estas referencias se resume para cumplir sus términos de licencia.
