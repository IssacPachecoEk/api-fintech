# Suite de seguridad

Esta suite solo está autorizada contra el entorno local creado por este repositorio. No debe ejecutarse contra sistemas de terceros ni entornos productivos sin autorización escrita y alcance definido.

## Cobertura

- Autenticación obligatoria de rutas de negocio, salud y documentación.
- Bypass mediante token incorrecto, esquema distinto, query string, cookie y cabeceras duplicadas.
- Comparación en tiempo constante y ausencia del secreto en respuestas/OpenAPI.
- Host header injection, `TRACE` y `X-HTTP-Method-Override`.
- Payloads sobredimensionados y `Content-Length` ambiguo.
- Probes de SQL injection y XSS reflejado.
- Cabeceras CSP, anti-clickjacking, no-sniff, no-referrer y no-store.
- SAST con Bandit.
- Auditoría de dependencias con `pip-audit`.
- DAST determinista contra el stack real mediante `security/live_pentest.py`.

La suite comprueba regresiones conocidas y configuraciones concretas. No demuestra ausencia total de vulnerabilidades. Para producción se requiere además revisión manual, modelado de amenazas, gestión centralizada de secretos, TLS, monitoreo, pruebas de infraestructura y evaluación periódica independiente.

## Ejecución

Con `SECRET_TOKEN` definido en `.env`:

```bash
docker compose --profile test run --build --rm test
docker compose --profile security run --build --rm security-check
docker compose up --build -d
docker compose --profile pentest run --build --rm pentest
docker compose down
```

El DAST activo puede crear tráfico y debe ejecutarse únicamente sobre el entorno local desechable.
