"""Qué puede salir hacia la telemetría: metadatos sí, contenido no.

El texto de una excepción puede traer lo que escribió el usuario, lo que respondió el LLM (un
ValidationError incluye `input_value`) o hasta una clave (un 401 que repite el header). Por eso a
las trazas van el tipo de error y códigos estructurados, nunca `str(e)`. El detalle completo
sigue llegando al agente (para que se corrija) y a la respuesta de la tool, que no se trazan.
"""
from __future__ import annotations

import os

from pydantic import ValidationError

# Variables de entorno cuyos valores nunca pueden aparecer en una traza.
VARIABLES_SECRETAS = ("GEMINI_API_KEY", "ANTHROPIC_API_KEY", "LANGFUSE_SECRET_KEY",
                      "LANGFUSE_PUBLIC_KEY")
REDACTADO = "[REDACTADO]"
_MIN_LARGO_SECRETO = 8  # valores cortos ("k" en tests) darían falsos positivos


def codigos_validacion(e: ValidationError) -> list[str]:
    """`campo.anidado:tipo_de_error` por cada error, sin los valores de entrada."""
    return [f"{'.'.join(str(x) for x in err['loc']) or '(entrada)'}:{err['type']}"
            for err in e.errors()]


def describir_error(e: BaseException) -> dict:
    """Metadatos seguros de una excepción: tipo, status HTTP si lo hay y códigos de validación."""
    datos: dict = {"error_tipo": type(e).__name__}
    status = getattr(e, "status_code", None) or getattr(e, "code", None)
    if isinstance(status, int):
        datos["status"] = status
    if isinstance(e, ValidationError):
        datos["error_codigos"] = codigos_validacion(e)
    return datos


def redactar_secretos(texto: str) -> str:
    """Última defensa: reemplaza cualquier valor de clave del entorno que se haya colado."""
    for var in VARIABLES_SECRETAS:
        valor = os.getenv(var, "")
        if len(valor) >= _MIN_LARGO_SECRETO and valor in texto:
            texto = texto.replace(valor, REDACTADO)
    return texto
