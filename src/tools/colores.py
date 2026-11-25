"""Sugerencia determinista de combinaciones de colores a partir de reglas por ambiente y estilo."""
from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel

from src.catalogo.modelos import Placa

REGLAS = Path(__file__).resolve().parents[1] / "skills" / "combinacion-colores" / "resources" / "reglas_color.yaml"


class Combinacion(BaseModel):
    cuerpo: str
    frentes: str
    motivo: str


def _cargar_reglas() -> dict:
    return yaml.safe_load(REGLAS.read_text(encoding="utf-8"))


def _candidatas(placas: list[Placa], criterio: dict) -> list[str]:
    return sorted(p.codigo for p in placas if p.familia == criterio["familia"] and p.tono == criterio["tono"])


def sugerir_colores(ambiente: str, estilo: str, placas: list[Placa], max_resultados: int = 3) -> list[Combinacion]:
    regla = (_cargar_reglas().get("ambientes") or {}).get(ambiente, {}).get(estilo)
    if not regla or max_resultados <= 0:
        return []
    cuerpos = _candidatas(placas, regla["cuerpo"])
    frentes = _candidatas(placas, regla["frentes"])
    if not cuerpos or not frentes:
        return []
    res: list[Combinacion] = []
    for i, c in enumerate(cuerpos[:max_resultados]):
        # frente rotado para variar; el mismo producto sólo si no hay alternativa
        orden = [frentes[(i + k) % len(frentes)] for k in range(len(frentes))]
        f = next((x for x in orden if x != c), c)
        res.append(Combinacion(cuerpo=c, frentes=f, motivo=regla["motivo"]))
    return res
