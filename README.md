# API de ejecución de transacciones

API REST para validar, ejecutar, persistir y consultar transacciones financieras `CREDIT` y `DEBIT`. La ejecución se delega a un proveedor externo simulado en Node.js; el servicio no administra balances ni bloqueos de cuenta.

## Tecnologías

| Componente | Versión |
|---|---:|
| Python | 3.15.2 |
| FastAPI | 0.165.2 |
| PostgreSQL | 19 |
| Redis Server | 8.12.0 |
| Node.js (mock del proveedor) | 24.14.1 |

Las versiones solicitadas se fijaron contra sus publicaciones oficiales: [FastAPI 0.165.2 en PyPI](https://pypi.org/project/fastapi/0.165.2/), [Python oficial en Docker Hub](https://hub.docker.com/_/python), [PostgreSQL oficial en Docker Hub](https://hub.docker.com/_/postgres) y [Redis oficial en Docker Hub](https://hub.docker.com/_/redis). El contenido de estas referencias se resume aquí para cumplir sus términos de licencia.

## Funcionalidad

- Autenticación Bearer obligatoria en **todos** los endpoints y documentación.
- `SECRET_TOKEN` obligatorio, mínimo de 32 caracteres ASCII y comparación en tiempo constante.
- Límite de cuerpo, validación de host y cabeceras defensivas en todas las respuestas.
- `POST /transactions`: valida reglas de negocio, llama al proveedor y persiste el resultado.
- `GET /transactions`: filtra por `accountId`, `status` y `type`, con paginación mediante `page` y `limit`.
- Caché Redis para `GET /transactions` con TTL exacto de **7200 segundos (2 horas)**.
- Invalidación O(1) de la caché mediante una clave de generación al persistir una transacción.
- Migraciones de esquema con Alembic.
- Documentación OpenAPI en `/docs`, `/redoc` y `/openapi.json`.
- Mock configurable del proveedor externo ejecutado sobre la imagen oficial de Node.js.
- Pruebas unitarias de reglas, servicio, caché, cliente HTTP y contrato API.

Los endpoints operativos (`/health`) y la documentación no se almacenan en caché. No representan consultas de transacciones y deben reflejar el estado actual del proceso.

## Inicio rápido con Docker Compose

### Requisitos

- Docker Engine con Docker Compose.
- Puerto local `8000` disponible, o un valor alternativo para `API_PORT` en `.env`.

### Levantar el entorno

```bash
cp .env.example .env
sed -i "s/^SECRET_TOKEN=.*/SECRET_TOKEN=$(openssl rand -hex 32)/" .env
docker compose up --build -d
docker compose ps
```

En PowerShell:

```powershell
$token = [Convert]::ToHexString(
  [Security.Cryptography.RandomNumberGenerator]::GetBytes(32)
)
(Get-Content .env.example) `
  -replace '^SECRET_TOKEN=.*$', "SECRET_TOKEN=$token" |
  Set-Content .env
docker compose up --build -d
docker compose ps
```

Compose inicia:

- API FastAPI: <http://localhost:8000>
- Swagger UI: <http://localhost:8000/docs>
- Mock Node.js: `provider-mock:3001` dentro de la red de Compose.
- PostgreSQL 19: `postgres:5432` dentro de la red de Compose.
- Redis 8.12.0: `redis:6379` dentro de la red de Compose.

PostgreSQL, Redis y el proveedor no publican puertos al host por defecto. Esta configuración evita exponer dependencias internas y conflictos con instalaciones locales.

El servicio `migrate` ejecuta `alembic upgrade head` antes de iniciar la API. Los datos de PostgreSQL quedan en el volumen `postgres_data`.

## Autenticación

Toda petición debe incluir el valor exacto de `SECRET_TOKEN` mediante el esquema Bearer:

```http
Authorization: Bearer YOUR_SECRET_TOKEN
```

El token no se acepta por query string, cookie ni cabeceras alternativas. Las solicitudes sin token, con un token incorrecto o con dos cabeceras `Authorization` retornan HTTP `401` y `WWW-Authenticate: Bearer`. La comparación usa `secrets.compare_digest` y los errores nunca reflejan el secreto.

`/health`, `/docs`, `/redoc` y `/openapi.json` también están protegidos. Para abrir Swagger en un navegador se necesita una extensión o proxy local que agregue la cabecera `Authorization` tanto a `/docs` como a `/openapi.json`.

Para comprobar salud desde una terminal:

```bash
curl --header "Authorization: Bearer YOUR_SECRET_TOKEN" http://localhost:8000/health
```

Para detener los contenedores sin borrar los datos:

```bash
docker compose down
```

`docker compose down -v` también elimina el volumen y todas las transacciones almacenadas.

## Uso de la API

### Ejecutar una transacción

```bash
curl --request POST http://localhost:8000/transactions \
  --header "Authorization: Bearer YOUR_SECRET_TOKEN" \
  --header "Content-Type: application/json" \
  --data '{
    "accountId": "acc-123456",
    "type": "CREDIT",
    "amount": 1500.00,
    "currency": "MXN",
    "description": "Transferencia recibida"
  }'
```

Respuesta aprobada, HTTP `201`:

```json
{
  "id": "b98b7f26-c22d-471d-9215-7858ee7b019b",
  "accountId": "acc-123456",
  "type": "CREDIT",
  "amount": 1500.0,
  "currency": "MXN",
  "description": "Transferencia recibida",
  "status": "EXECUTED",
  "providerTransactionId": "txn-789",
  "balanceAfter": 12500.0,
  "createdAt": "2025-03-15T10:30:00Z"
}
```

Los cálculos y la persistencia usan `Decimal`/`NUMERIC`; la respuesta usa números JSON para respetar el contrato del reto.

### Consultar transacciones

```bash
curl --header "Authorization: Bearer YOUR_SECRET_TOKEN" \
  "http://localhost:8000/transactions?accountId=acc-123456&status=EXECUTED&type=CREDIT&page=1&limit=20"
```

Respuesta:

```json
{
  "items": [],
  "total": 0,
  "page": 1,
  "limit": 20,
  "pages": 0
}
```

Valores de filtro:

- `status`: `EXECUTED`, `REJECTED`, `FAILED`.
- `type`: `CREDIT`, `DEBIT`.
- `page`: entero mayor o igual a 1.
- `limit`: entre 1 y 100.

## Reglas de negocio

Las validaciones se ejecutan antes de invocar al proveedor:

1. El monto debe ser mayor a `1.00`.
2. Un `DEBIT` no puede exceder `10000.00`.
3. Un `CREDIT` no tiene límite de negocio.
4. La única moneda aceptada es `MXN`.
5. Los montos admiten como máximo dos decimales.
6. Los únicos tipos válidos son `CREDIT` y `DEBIT`.

Los errores de regla retornan HTTP `422`, un código estable, el campo y un mensaje descriptivo. PostgreSQL repite las restricciones principales mediante `CHECK` como defensa adicional.

## Comportamiento del proveedor mock

Contrato implementado: `POST /provider/v1/execute`.

| `accountId` | Comportamiento |
|---|---|
| Cualquier valor válido | HTTP 200, `APPROVED` |
| `acc-insufficient` | HTTP 422, `REJECTED/INSUFFICIENT_FUNDS` |
| `acc-provider-error` | HTTP 500, rechazo estructurado |
| `acc-timeout` | Demora 5 segundos; la API vence a los 3 segundos |

Una respuesta de rechazo que cumple el contrato se persiste como `REJECTED` y la API retorna la transacción creada con HTTP `201`. Un timeout, error de red o cuerpo que no cumple el contrato se persiste como `FAILED`; la API retorna HTTP `503` e incluye el `transactionId` para poder consultarlo.

No se reintenta automáticamente el `POST` al proveedor. El contrato no define una clave de idempotencia y un reintento podría ejecutar dos veces una operación financiera cuyo primer resultado se perdió.

## Caché

`GET /transactions` usa Redis con TTL de `7200` segundos. La clave incluye todos los filtros y la paginación. Cada escritura incrementa `transactions:version`; las consultas posteriores usan la nueva generación, mientras las claves antiguas expiran por TTL. Esta estrategia evita `SCAN`/`DEL` sobre muchas claves.

La caché aplica *fail-open*: si Redis no está disponible, las consultas continúan contra PostgreSQL. Una caída de caché no impide ejecutar ni consultar transacciones.

Para inspeccionar las claves en desarrollo:

```bash
docker compose exec redis redis-cli --scan --pattern "transactions:*"
```

## Seguridad y pentesting

El middleware de seguridad se ejecuta antes del enrutamiento y cubre también rutas inexistentes. Además de la autenticación, aplica:

- Límite predeterminado de `16384` bytes por request.
- Rechazo de `Content-Length` duplicado o inválido.
- Lista permitida de hosts para reducir ataques de `Host` header.
- CSP, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Permissions-Policy` y `Cache-Control: no-store`.
- HSTS cuando el transporte recibido por la aplicación es HTTPS.
- Ocultamiento de la cabecera `Server` de Uvicorn.
- Límite de concurrencia y keep-alive corto en el contenedor.

La suite se encuentra en `tests/security/` y `security/live_pentest.py`. Solo está autorizada contra el entorno local de este repositorio.

```bash
# Regresiones de seguridad y funcionales
docker compose --profile test run --build --rm test

# SAST y vulnerabilidades de dependencias
docker compose --profile security run --build --rm security-check

# DAST contra el stack local en ejecución
docker compose up --build -d
docker compose --profile pentest run --build --rm pentest
docker compose down
```

La suite prueba bypasses de autenticación, cabeceras duplicadas, SQL injection, XSS reflejado, métodos inesperados, host injection, límites de request, exposición de secretos y cabeceras defensivas. Ninguna prueba automatizada garantiza ausencia total de vulnerabilidades; `security/README.md` describe alcance y controles adicionales para producción.

El workflow `.github/workflows/nightly-security.yml` se ejecuta diariamente a las `23:00 UTC` y también mediante `workflow_dispatch`:

- **Trivy 0.77.0:** vulnerabilidades `HIGH/CRITICAL`, configuraciones IaC y secretos.
- **Semgrep 1.188.0:** reglas para Python, OWASP Top Ten, Docker, Terraform y Kubernetes.
- **Gitleaks 8.30.1:** historial Git completo y detección de secretos con binario verificado por SHA-256.

GitHub interpreta todos los cron en UTC. Para ejecutar a las 23:00 de una zona horaria local se debe convertir el valor del cron.

## Pruebas y calidad

Ejecutar las pruebas Python dentro de una imagen Python 3.15:

```bash
docker compose --profile test run --build --rm test
```

Ejecutar el linter en la misma imagen:

```bash
docker compose --profile test run --build --rm test ruff check .
```

Pruebas del mock con Node.js 24 instalado localmente:

```bash
cd provider-mock
npm test
```

Para desarrollo local sin Docker se requiere Python 3.15:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
pytest
ruff check .
```

En PowerShell, la activación es `.\.venv\Scripts\Activate.ps1`.

## CI/CD y despliegue Kubernetes

El workflow `.github/workflows/ci-terraform.yml` contiene los stages `Unit Tests`, `Checkov Scan`, `Terraform Validate`, `Terraform Plan` y `Terraform Apply`. Todos los actions están fijados por SHA; un push a `main` solo genera plan y el apply requiere `workflow_dispatch`. Para que GitHub imponga aprobación y limite los despliegues a `main`, el environment `production` debe configurarse con `Required reviewers` y una `Deployment branch rule`; declarar el environment en YAML por sí solo no activa esas protecciones.

La carpeta [`infra-cloud`](infra-cloud/README.md) contiene Terraform y manifiestos Kubernetes para desplegar sobre un clúster Amazon EKS existente. Incluye Namespace, Deployment, Service, Ingress TLS, NetworkPolicy, PodDisruptionBudget y ServiceAccount. La imagen debe publicarse en Amazon ECR por digest; PostgreSQL y Redis se asumen Amazon RDS y ElastiCache administrados. GitHub usa OIDC para asumir un rol temporal y Terraform guarda estado cifrado con KMS en S3.

Checkov analiza Terraform, Kubernetes, Dockerfiles, GitHub Actions y secretos. La configuración actual pasa `387` controles sin findings ni skips.

## Arquitectura y decisiones

```text
app/
├── api/              # Rutas HTTP, dependencias y esquemas
├── application/      # Casos de uso y puertos
├── domain/           # Entidades, estados y reglas puras
└── infrastructure/   # PostgreSQL, Redis y cliente del proveedor
```

- **PostgreSQL** conserva resultados financieros de forma durable y permite índices compuestos para los filtros requeridos.
- **SQLAlchemy asíncrono + psycopg** evita bloquear el event loop durante I/O.
- **Decimal/NUMERIC** evita usar coma flotante en validaciones y almacenamiento monetario.
- **Índices** cubren orden temporal y filtros por cuenta, estado y tipo.
- **Pool HTTP** reutiliza conexiones al proveedor y limita el tiempo de espera.
- **Dos workers de Uvicorn** permiten aprovechar más de un núcleo en el entorno de ejemplo.
- **Paginación por página** respeta el contrato solicitado. Para recorridos muy profundos y millones de filas se recomienda evolucionar el contrato a paginación por cursor.
- **Migración separada** evita crear tablas durante el arranque de cada worker.

La llamada externa ocurre antes de la escritura local, como exige el flujo. Si PostgreSQL falla después de una aprobación, el proveedor podría haber ejecutado una operación que aún no quedó registrada. En producción, el contrato debería incorporar idempotencia y un proceso de conciliación u outbox para resolver esa ventana de consistencia.

## Variables de entorno

| Variable | Predeterminado | Uso |
|---|---|---|
| `SECRET_TOKEN` | obligatorio, sin valor predeterminado | Token Bearer global; 32-256 caracteres ASCII sin espacios |
| `MAX_REQUEST_BODY_BYTES` | `16384` | Tamaño máximo del cuerpo HTTP |
| `ALLOWED_HOSTS` | `localhost`, `127.0.0.1`, `testserver`, `api` | Hosts HTTP permitidos |
| `DATABASE_URL` | conexión PostgreSQL local | URL SQLAlchemy/psycopg |
| `REDIS_URL` | `redis://localhost:6379/0` | Caché |
| `PROVIDER_BASE_URL` | `http://localhost:3001` | Proveedor externo |
| `PROVIDER_TIMEOUT_SECONDS` | `3` | Timeout HTTP |
| `CACHE_TTL_SECONDS` | `7200` | TTL de consultas GET |
| `DATABASE_POOL_SIZE` | `10` | Conexiones persistentes por worker |
| `DATABASE_MAX_OVERFLOW` | `20` | Conexiones temporales por worker |

Las credenciales incluidas son solo para desarrollo local. `SECRET_TOKEN` debe generarse con al menos 256 bits de entropía, rotarse ante cualquier sospecha de exposición e inyectarse desde un gestor de secretos en producción. PostgreSQL y Redis no deben publicarse fuera de la red privada. Un secreto compartido satisface este contrato, pero una API financiera real debería usar identidades individuales, OAuth 2.0/OIDC, scopes, expiración y auditoría por actor.

## Uso de inteligencia artificial

Se utilizó Kiro con el modelo GPT-5.6 Sol para generar codigo de este proyecto, proponer la separación de capas, preparar pruebas y redactar documentación. Las decisiones se comprobaron mediante pruebas automatizadas y una ejecución integral con Docker Compose. La responsabilidad de revisar el diseño y el código entregado sigue siendo del autor.
