"""Metricas de evaluacion: comparacion de despieces, percentiles y comparacion de especs."""
from __future__ import annotations

import math
from typing import Any

from pydantic import ValidationError

from src.despiece.especs import EspecBajoMesada, EspecPlacard
from src.despiece.modelos import Pieza

LADOS = ("l1", "l2", "a1", "a2")
DESCUENTO_CANTO_MM = 2


def _cantos(p: Pieza) -> frozenset[str]:
    return frozenset(l for l in LADOS if getattr(p, f"canto_{l}"))


def _coincide(p: Pieza, e: dict, tol: float) -> bool:
    if p.designacion != e["designacion"] or p.cantidad != e["cantidad"]:
        return False
    if abs(p.largo_final - e["largo"]) > tol or abs(p.ancho_final - e["ancho"]) > tol:
        return False
    if "espesor" in e and abs(p.espesor - e["espesor"]) > tol:
        return False
    if "largo_corte" in e and abs(p.largo_corte(DESCUENTO_CANTO_MM) - e["largo_corte"]) > tol:
        return False
    if "ancho_corte" in e and abs(p.ancho_corte(DESCUENTO_CANTO_MM) - e["ancho_corte"]) > tol:
        return False
    return True


def _describir(p: Pieza) -> dict:
    return {"designacion": p.designacion, "cantidad": p.cantidad, "largo": p.largo_final,
            "ancho": p.ancho_final, "cantos": sorted(_cantos(p))}


def comparar_piezas(obtenidas: list[Pieza], esperadas: list[dict], tolerancia_mm: float = 1) -> dict:
    """Compara el despiece obtenido contra el esperado.

    exactitud_piezas: fraccion de esperadas con designacion, cantidad y medidas (finales y, si se
    indican, de corte) dentro de la tolerancia. exactitud_cantos: sobre las piezas coincidentes,
    fraccion con los cuatro lados de canto iguales. faltantes: esperadas sin pareja; sobrantes:
    obtenidas que no coincidieron con ninguna esperada.
    """
    libres = list(range(len(obtenidas)))
    faltantes: list[dict] = []
    cantos_ok = 0
    coincidentes = 0
    for e in esperadas:
        idx = next((i for i in libres if _coincide(obtenidas[i], e, tolerancia_mm)), None)
        if idx is None:
            faltantes.append(e)
            continue
        libres.remove(idx)
        coincidentes += 1
        if "cantos" not in e or _cantos(obtenidas[idx]) == frozenset(e["cantos"]):
            cantos_ok += 1
    n = len(esperadas)
    return {
        "exactitud_piezas": coincidentes / n if n else 1.0,
        "exactitud_cantos": cantos_ok / coincidentes if coincidentes else (1.0 if not n else 0.0),
        "faltantes": faltantes,
        "sobrantes": [_describir(obtenidas[i]) for i in libres],
    }


def percentil(valores: list[float], p: float) -> float | None:
    """Percentil con interpolacion lineal; None si no hay datos."""
    if not valores:
        return None
    v = sorted(valores)
    if len(v) == 1:
        return float(v[0])
    k = (len(v) - 1) * p / 100
    lo, hi = math.floor(k), math.ceil(k)
    return float(v[lo] + (v[hi] - v[lo]) * (k - lo))


def _normalizar_espec(espec: Any) -> Any:
    """Pasa medidas con unidad ("80 cm") a mm; si no valida, devuelve el dict tal cual."""
    if not isinstance(espec, dict):
        return espec
    modelo = EspecPlacard if espec.get("tipo") == "placard" else EspecBajoMesada
    try:
        return modelo.model_validate(espec).model_dump()
    except ValidationError:
        return espec


def _contiene(obtenido: Any, esperado: Any) -> bool:
    if isinstance(esperado, dict):
        return isinstance(obtenido, dict) and all(
            k in obtenido and _contiene(obtenido[k], v) for k, v in esperado.items())
    if isinstance(esperado, list):
        return (isinstance(obtenido, list) and len(obtenido) == len(esperado)
                and all(_contiene(o, e) for o, e in zip(obtenido, esperado)))
    if isinstance(esperado, (int, float)) and not isinstance(esperado, bool):
        return isinstance(obtenido, (int, float)) and abs(obtenido - esperado) < 1e-6
    return obtenido == esperado


def espec_contiene(obtenida: dict | None, esperada: dict) -> bool:
    """True si la espec obtenida (normalizada a mm) contiene todos los campos esperados."""
    if not obtenida:
        return False
    return _contiene(_normalizar_espec(obtenida), esperada)
