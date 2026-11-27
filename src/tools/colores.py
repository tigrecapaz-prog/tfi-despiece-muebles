"""Sugerencia determinista de combinaciones de colores a partir de reglas por ambiente y estilo."""
from __future__ import annotations

import unicodedata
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


_REGLAS_INICIALES = _cargar_reglas()
AMBIENTES: tuple[str, ...] = tuple(_REGLAS_INICIALES.get("ambientes") or {})
ESTILOS: tuple[str, ...] = tuple(dict.fromkeys(
    e for estilos in (_REGLAS_INICIALES.get("ambientes") or {}).values() for e in estilos))


def _sin_acentos(texto: str) -> str:
    base = unicodedata.normalize("NFKD", texto.strip().lower())
    return "".join(c for c in base if not unicodedata.combining(c))


def normalizar_clave(valor, validas: tuple[str, ...]):
    """Lleva "Bano", "baño", "Nórdico"... a la clave de las reglas; si no coincide, lo deja igual."""
    if not isinstance(valor, str):
        return valor
    return {_sin_acentos(k): k for k in validas}.get(_sin_acentos(valor), valor)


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
