"""Contrato de la decisión del LLM en cada paso del agente (sólo decide, nunca calcula)."""
from typing import Literal

from pydantic import BaseModel, Field


class AccionAgente(BaseModel):
    accion: Literal["preguntar", "usar_tool", "proponer_revision"] = Field(
        description="preguntar: le hablás al usuario; usar_tool: ejecutás una tool; "
                    "proponer_revision: el despiece está listo para que el usuario lo apruebe.")
    mensaje: str = Field(default="", description="Texto para el usuario, en español llano.")
    tool: str | None = Field(default=None, description="Nombre de la tool (sólo con usar_tool).")
    args: dict = Field(default_factory=dict, description="Argumentos de la tool (sólo con usar_tool).")
