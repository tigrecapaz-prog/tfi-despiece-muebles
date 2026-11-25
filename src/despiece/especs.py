"""Especificaciones de diseño (entrada de los generadores). Unidades: mm."""
from typing import Literal

from pydantic import BaseModel

from src.despiece.medidas import Medida


class ModuloBajo(BaseModel):
    ancho: Medida
    frente: Literal["puertas", "cajones"]
    n_puertas: int = 0
    alturas_cajones: list[Medida] = []
    estante: bool = False
    corredera: str | None = None
    bisagra: str | None = None


class EspecBajoMesada(BaseModel):
    tipo: Literal["bajo_mesada", "vanitory"]
    ancho_total: Medida
    alto_total: Medida
    profundidad: Medida
    modulos: list[ModuloBajo]
    material_cuerpo: str
    material_frentes: str
    material_fondo: str = "FONDO-MDF-55-BL"
    con_fondo: bool = True
    tirador: Literal["tirador", "gola_melamina", "gola_aluminio", "push"] = "tirador"


def dividir_en_modulos(ancho_total: float, ancho_max: float) -> list[float]:
    """Cantidad mínima de módulos iguales que no superen ancho_max."""
    n = 1
    while ancho_total / n > ancho_max + 1e-9:
        n += 1
    return [ancho_total / n] * n


class CuerpoPlacard(BaseModel):
    estantes: int = 0
    barral: bool = False
    alturas_cajones: list[Medida] = []
    corredera: str | None = None


class EspecPlacard(BaseModel):
    tipo: Literal["placard"]
    ancho_total: Medida
    alto_total: Medida
    profundidad: Medida
    puertas: Literal["corredizas", "batientes"]
    n_hojas: int
    kit_corrediza: str | None = None
    bisagra: str | None = None
    baulera: bool = True
    piso: bool = False
    cuerpos: list[CuerpoPlacard] = []
    material_cuerpo: str
    material_frentes: str
