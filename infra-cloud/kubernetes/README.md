# Manifiestos Kubernetes

Esta carpeta contiene los manifiestos que Terraform renderiza y aplica sobre el clúster Amazon EKS existente. Los recursos despliegan únicamente la API FastAPI; PostgreSQL y Redis se consumen desde Amazon RDS y Amazon ElastiCache.

## Importante: no ejecutar directamente con `kubectl apply`

Los archivos son plantillas y contienen expresiones como `${namespace}`, `${replicas}` y `${ingress_host}`. Terraform las procesa mediante `templatefile()` y `yamldecode()` desde `infra-cloud/main.tf`.

Además, `deployment.yaml` contiene una imagen ficticia con digest en ceros para que el manifiesto sea válido y pueda analizarse con Checkov. Terraform reemplaza esa imagen por `var.api_image`, cuyo valor debe incluir un digest SHA-256 real.

Por estas razones, no se debe ejecutar:

```bash
kubectl apply -f infra-cloud/kubernetes/
```

El despliegue correcto es:

```bash
cd infra-cloud
terraform plan
terraform apply
```

## Orden lógico de creación

Terraform controla las dependencias entre recursos:

1. `namespace.yaml` crea el namespace.
2. `service-account.yaml` y el Secret administrado desde `main.tf` se crean dentro del namespace.
3. `deployment.yaml` crea los pods después del ServiceAccount y del Secret.
4. `service.yaml` expone los pods dentro del clúster.
5. `network-policy.yaml` restringe quién puede comunicarse con los pods.
6. `pod-disruption-budget.yaml` protege la disponibilidad durante interrupciones voluntarias.
7. `ingress.yaml` publica el Service mediante HTTPS.

## Variables interpoladas

| Expresión | Origen Terraform | Uso |
|---|---|---|
| `${namespace}` | `var.namespace` | Namespace de todos los recursos |
| `${replicas}` | `var.replicas` | Cantidad de pods de la API |
| `${worker_count}` | `var.worker_count` | Workers de Uvicorn por pod |
| `${ingress_host}` | `var.ingress_host` | Nombre DNS público |
| `${ingress_class}` | `var.ingress_class_name` | IngressClass instalada |
| `${ingress_namespace}` | `var.ingress_namespace` | Namespace autorizado por NetworkPolicy |
| `${tls_secret_name}` | `var.tls_secret_name` | Secret TLS utilizado por el Ingress |

La imagen no se interpola directamente en el YAML. `main.tf` reemplaza el campo `containers[0].image` después de decodificar la plantilla y valida que `var.api_image` use un digest real.

---

## `namespace.yaml`

Crea el namespace definido por `${namespace}` y establece etiquetas comunes:

- `app.kubernetes.io/part-of`: agrupa los recursos de la aplicación.
- `app.kubernetes.io/managed-by: terraform`: identifica a Terraform como propietario.

También activa Pod Security Admission en nivel `restricted`:

- `enforce`: rechaza pods que no cumplan el estándar.
- `audit`: registra incumplimientos.
- `warn`: muestra advertencias al crear recursos.
- `enforce-version: latest`: usa la versión del estándar incluida en el clúster.

Esto impide desplegar pods privilegiados, root o con configuraciones incompatibles con el nivel restringido.

## `service-account.yaml`

Crea el ServiceAccount `transactions-api` que utiliza el Deployment.

```yaml
automountServiceAccountToken: false
```

La API no llama al API Server de Kubernetes, por lo que no necesita un token dentro del pod. Deshabilitar el montaje reduce el impacto de una posible intrusión al contenedor.

Este ServiceAccount no contiene permisos RBAC. Si en el futuro la aplicación necesita consultar Kubernetes, se deben crear Roles y RoleBindings con permisos mínimos y revisar esta decisión.

## `deployment.yaml`

Es el manifiesto principal de la aplicación.

### Estrategia y disponibilidad

- Ejecuta `${replicas}` pods; Terraform exige al menos dos.
- `maxUnavailable: 0` evita eliminar pods disponibles durante una actualización.
- `maxSurge: 1` permite crear un pod adicional temporal.
- `minReadySeconds: 10` exige estabilidad antes de considerar disponible un pod.
- `revisionHistoryLimit: 5` limita el historial de ReplicaSets.
- `topologySpreadConstraints` intenta distribuir las réplicas entre nodos diferentes.

### Imagen

El valor incluido en el archivo:

```text
ghcr.io/example/fintech-transacciones@sha256:000...000
```

es solamente un placeholder analizable por herramientas IaC. Terraform lo reemplaza por una imagen inmutable, normalmente almacenada en Amazon ECR:

```text
123456789012.dkr.ecr.us-east-1.amazonaws.com/fintech-transacciones@sha256:<digest-real>
```

`imagePullPolicy: Always` obliga al nodo a comprobar la referencia antes del arranque. El rol de los nodos EKS debe tener permiso para descargar la imagen desde ECR.

### Arranque, Secrets y migraciones

Terraform crea el Secret `transactions-api-secrets` desde `infra-cloud/main.tf`. El Secret no aparece como YAML para evitar valores sensibles versionados.

El Deployment lo monta en:

```text
/var/run/secrets/transactions
```

con permisos `0440`. El proceso de inicio lee estos archivos y exporta:

- `SECRET_TOKEN`
- `DATABASE_URL`
- `REDIS_URL`
- `PROVIDER_BASE_URL`
- `CACHE_TTL_SECONDS`
- `PROVIDER_TIMEOUT_SECONDS`
- `MAX_REQUEST_BODY_BYTES`
- `ALLOWED_HOSTS`

Antes de iniciar Uvicorn, el contenedor:

1. Abre una conexión a PostgreSQL.
2. Obtiene el advisory lock `742091337`.
3. Ejecuta `alembic upgrade head`.
4. Libera el lock.
5. Inicia Uvicorn.

El advisory lock serializa las migraciones cuando varias réplicas arrancan al mismo tiempo. Si Alembic falla, el shell usa `-e`, el contenedor termina y Kubernetes vuelve a intentarlo; Uvicorn no arranca con un esquema incompleto.

### Seguridad del pod

El pod y el contenedor:

- Ejecutan UID/GID `10001`.
- Exigen `runAsNonRoot`.
- Usan seccomp `RuntimeDefault`.
- Deshabilitan `hostNetwork`, `hostPID` y `hostIPC`.
- Deshabilitan escalamiento de privilegios.
- Eliminan todas las capabilities Linux.
- Usan filesystem raíz de solo lectura.
- No montan el token del ServiceAccount.

El volumen `emptyDir` en `/tmp` proporciona un área temporal escribible con límite de `64Mi`.

### Recursos

Requests por pod:

- CPU: `100m`.
- Memoria: `128Mi`.
- Almacenamiento efímero: `64Mi`.

Límites por pod:

- CPU: `1` core.
- Memoria: `512Mi`.
- Almacenamiento efímero: `256Mi`.

Estos valores son iniciales. Se deben ajustar con métricas reales de CPU, memoria, latencia y concurrencia.

### Probes

Las tres probes llaman a `/health` con el Bearer token leído directamente del volumen:

- `startupProbe`: concede hasta 150 segundos para migraciones y arranque.
- `readinessProbe`: decide si el pod puede recibir tráfico.
- `livenessProbe`: reinicia el contenedor si deja de responder.

Se usa una probe `exec` porque Kubernetes no puede interpolar un Secret directamente dentro de un header de una probe HTTP.

## `service.yaml`

Crea un Service `ClusterIP` llamado `transactions-api`.

- Expone el puerto interno `80`.
- Redirige al puerto nombrado `http` del contenedor, que corresponde a `8000`.
- Selecciona pods con `app.kubernetes.io/name: transactions-api`.

El Service no publica un LoadBalancer directamente. El acceso externo ocurre exclusivamente mediante el Ingress TLS.

## `ingress.yaml`

Publica la API con el hostname `${ingress_host}`.

Configuración principal:

- Usa la clase `${ingress_class}`, `nginx` por defecto.
- Obliga redirección HTTPS.
- Limita el cuerpo a `16k`, consistente con `MAX_REQUEST_BODY_BYTES=16384`.
- Configura timeout de lectura de 10 segundos.
- Usa el Secret TLS `${tls_secret_name}`.
- Envía todas las rutas `/` al Service `transactions-api`.

El NGINX Ingress Controller y el Secret TLS deben existir antes del apply. En AWS, el Secret puede administrarse mediante cert-manager, External Secrets u otro proceso aprobado. Si se sustituye NGINX por AWS Load Balancer Controller, deben revisarse las anotaciones, la IngressClass, TLS y la NetworkPolicy.

## `network-policy.yaml`

Aplica una política de entrada a los pods de la API.

Solo acepta tráfico TCP al puerto `8000` desde namespaces cuyo nombre sea `${ingress_namespace}`. El valor predeterminado es `ingress-nginx`.

La política no restringe egress. La API necesita conectarse a:

- DNS del clúster.
- Amazon RDS.
- Amazon ElastiCache.
- Proveedor externo.

Para limitar egress se necesitan los CIDR, security groups o políticas de red concretas del entorno AWS. Agregar un `policyTypes: Egress` sin esas reglas bloquearía esas dependencias.

La aplicación de NetworkPolicy requiere que el plugin de red del clúster la implemente. En EKS se debe habilitar la funcionalidad correspondiente del Amazon VPC CNI o utilizar otro motor compatible.

## `pod-disruption-budget.yaml`

Crea un PodDisruptionBudget con:

```yaml
minAvailable: 1
```

Durante interrupciones voluntarias, como actualizaciones de nodos o `kubectl drain`, Kubernetes debe mantener al menos una réplica disponible.

El PDB no protege contra fallas involuntarias, falta total de capacidad, errores de aplicación ni pérdida de dependencias externas. Funciona junto con las réplicas, la estrategia RollingUpdate y la distribución entre nodos.

## Secret administrado desde Terraform

Aunque no existe un `secret.yaml`, `infra-cloud/main.tf` crea `transactions-api-secrets` con `kubernetes_secret_v1`. Sus valores provienen de variables sensibles `TF_VAR_*` configuradas en GitHub Actions.

El Secret y sus valores quedan representados en el estado Terraform. Por eso el backend utiliza S3 con cifrado KMS y debe tener versionado, bloqueo público, política TLS, permisos mínimos y auditoría.

## Dependencias externas en AWS

Antes del despliegue deben existir:

- Clúster Amazon EKS.
- Nodos con acceso a Amazon ECR.
- NGINX Ingress Controller.
- Secret TLS.
- Amazon RDS for PostgreSQL con conectividad privada desde EKS.
- Amazon ElastiCache for Redis con conectividad privada desde EKS.
- Proveedor externo accesible por HTTPS.
- DNS apuntando al balanceador creado por el Ingress Controller.

## Diagnóstico

Comandos útiles después del apply:

```bash
kubectl -n fintech-transactions get deployment,pods,service,ingress,networkpolicy,pdb
kubectl -n fintech-transactions describe deployment transactions-api
kubectl -n fintech-transactions get events --sort-by=.lastTimestamp
kubectl -n fintech-transactions logs deployment/transactions-api --all-pods
```

Para comprobar el endpoint desde una máquina autorizada:

```bash
curl --header "Authorization: Bearer $SECRET_TOKEN" \
  https://transactions.example.com/health
```

No se debe imprimir el contenido del Secret ni ejecutar comandos que expongan sus valores en logs de CI.
