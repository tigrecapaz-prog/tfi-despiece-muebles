# Política de seguridad

## Reportar una vulnerabilidad

Reportala en forma privada desde la pestaña **Security → Report a vulnerability** de este
repositorio. No abras un issue público.

Es un proyecto académico: el soporte es *best-effort* y sólo sobre la rama `main`.

## Claves y datos

- Nunca se versionan claves: se usan en `.env` (ignorado por git) a partir de `.env.example`.
  GitHub bloquea además el push de secretos conocidos (secret scanning con push protection).
- La telemetría (trazas JSONL y Langfuse opcional) lleva sólo metadatos: nunca mensajes del
  usuario, respuestas del LLM ni claves. Lo verifica `tests/observabilidad/test_privacidad.py`.
