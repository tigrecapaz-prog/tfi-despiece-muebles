# Guía para asistentes de IA (Claude Code)

Agente de despiece de muebles de melamina (TFI ITBA). Python 3.12+, FastAPI, Streamlit,
LangGraph, MCP. Documentación completa en `README.md`.

## Flujo de trabajo (obligatorio)

`main` está protegida por un ruleset de GitHub: sólo se llega por PR, con los checks
`tests-y-gate (3.12)` y `tests-y-gate (3.14)` en verde, merge squash e historial lineal, sin
bypass. Los tags `v*` no se pueden borrar ni mover.

1. Trabajar siempre en una rama `claude/<tema>` creada desde `main` actualizada
   (`git switch main && git pull --ff-only && git switch -c claude/<tema>`).
2. Antes de pushear: `python -m pytest -q` y, si se tocó el agente o las evals,
   `python -m evals.run_eval --modo todo --llm fake --gate --salida <carpeta temporal>`.
3. `git push -u origin HEAD` y `gh pr create --base main --fill`.
4. Esperar `gh pr checks --watch`. Si el CI falla, corregir en la misma rama.
5. **No mergear sin el OK explícito del autor.** Con el OK: `gh pr merge --squash --delete-branch`.

Nunca: pushear a `main`, usar `--force`, usar `gh pr merge --admin`, modificar o desactivar
rulesets o la protección de ramas, mover o borrar tags (para una versión nueva se crea otro
tag). `.claude/settings.json` bloquea esos comandos.

## Reglas del proyecto

- El LLM nunca calcula medidas: el cálculo vive en tools deterministas (`src/despiece/`,
  `src/optimizador/`). Medidas en milímetros.
- Telemetría sin contenido: a trazas y Langfuse sólo van metadatos (lo fija
  `tests/observabilidad/test_privacidad.py`). Nunca imprimir ni commitear claves; `.env` está
  en `.gitignore`.
- No cambiar el nombre del job de CI ni su matriz sin actualizar los checks del ruleset.
- Textos de la app, documentación y commits en español rioplatense.
