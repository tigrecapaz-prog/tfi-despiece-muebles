"""Contrato de la decisión del LLM en cada paso del agente (sólo decide, nunca calcula)."""
import json
from typing import Literal

from pydantic import BaseModel, Field, model_validator
from pydantic.json_schema import SkipJsonSchema


class AccionAgente(BaseModel):
    accion: Literal["preguntar", "usar_tool", "proponer_revision"] = Field(
        description="preguntar: le hablás al usuario; usar_tool: ejecutás una tool; "
                    "proponer_revision: el despiece está listo para que el usuario lo apruebe.")
    mensaje: str = Field(default="", description="Texto para el usuario, en español llano.")
    tool: str | None = Field(default=None, description="Nombre de la tool (sólo con usar_tool).")
    # El LLM escribe los argumentos como texto JSON: con un objeto libre en la salida estructurada,
    # Gemini aplanaba los objetos anidados (p. ej. los módulos quedaban como lista de textos).
    args_json: str = Field(default="", description=(
        "Sólo con usar_tool: los argumentos de la tool como texto JSON que cumple su "
        "parameters_schema, p. ej. {\"espec\": {\"tipo\": \"bajo_mesada\", ...}}."))
    # Fuera del esquema del LLM; lo usan los guiones de prueba y el grafo (ya parseado).
    args: SkipJsonSchema[dict] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _parsear_args_json(self) -> "AccionAgente":
        if self.args_json.strip():
            try:
                valor = json.loads(self.args_json)
            except json.JSONDecodeError as e:
                raise ValueError(f"args_json no es JSON válido: {e}") from e
            if not isinstance(valor, dict):
                raise ValueError("args_json debe ser un objeto JSON")
            self.args = valor
        return self
