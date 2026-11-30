"""Normalización de medidas a milímetros."""
import re
from typing import Annotated

from pydantic import BeforeValidator, WithJsonSchema

_PATRON = re.compile(r"^(\d+(?:[.,]\d+)?)\s*(mm|cm|m)?$", re.IGNORECASE)
_FACTOR = {"mm": 1.0, "cm": 10.0, "m": 1000.0}


def normalizar_medida(valor: str | int | float) -> float:
    """Convierte una medida (con coma o punto decimal y unidad opcional) a mm.

    Sin unidad se asume milímetros. Lanza ValueError si no es válida o es <= 0.
    """
    if isinstance(valor, bool):
        raise ValueError(f"Medida inválida: {valor!r}")
    if isinstance(valor, (int, float)):
        mm = float(valor)
    else:
        m = _PATRON.match(str(valor).strip())
        if not m:
            raise ValueError(f"Medida inválida: {valor!r}")
        numero, unidad = m.groups()
        mm = float(numero.replace(",", ".")) * _FACTOR[(unidad or "mm").lower()]
    if not mm > 0 or mm == float("inf"):
        raise ValueError(f"La medida debe ser mayor que cero: {valor!r}")
    return round(mm, 6)


# El esquema que ve el LLM acepta número (mm) o el texto tal como lo dijo el usuario ("80 cm",
# "1,20 m"): así el modelo no convierte unidades; lo hace normalizar_medida.
Medida = Annotated[float, BeforeValidator(normalizar_medida), WithJsonSchema({
    "anyOf": [{"type": "number"}, {"type": "string"}],
    "description": "Medida en mm, o el texto tal como lo dijo el usuario, con unidad: '80 cm', '1,20 m'."})]
