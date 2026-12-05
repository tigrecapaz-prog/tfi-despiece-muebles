"""Contratos de las tools del agente: resultado uniforme y especificación de tool."""
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from pydantic import BaseModel


class ResultadoTool(BaseModel):
    ok: bool
    datos: dict | list | None = None
    error: str | None = None
    # Códigos sin contenido (campo:tipo, código de problema...) para la telemetría.
    error_codigos: list[str] = []


class ErrorDeTool(Exception):
    """Error de uso de una tool, con mensaje legible para el agente."""


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    schema: type[BaseModel]
    handler: Callable[..., Awaitable[Any]]
