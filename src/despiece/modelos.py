"""Modelos de dominio del despiece. Unidades: milímetros."""
from typing import Literal

from pydantic import BaseModel


class Pieza(BaseModel):
    """Pieza con medidas finales (terminadas).

    Convención (igual que OpenCutList): l1/l2 corren a lo largo del largo
    (descuentan del ancho); a1/a2 corren a lo largo del ancho (descuentan del largo).
    """

    designacion: str
    cantidad: int
    largo_final: float
    ancho_final: float
    espesor: float
    material: str
    canto_l1: bool = False
    canto_l2: bool = False
    canto_a1: bool = False
    canto_a2: bool = False
    veta: bool = False

    def largo_corte(self, descuento_mm: float) -> float:
        lados = int(self.canto_a1) + int(self.canto_a2)
        return self.largo_final - descuento_mm * lados

    def ancho_corte(self, descuento_mm: float) -> float:
        lados = int(self.canto_l1) + int(self.canto_l2)
        return self.ancho_final - descuento_mm * lados


class Problema(BaseModel):
    codigo: str
    mensaje: str
    severidad: Literal["error", "advertencia"]


class ItemHerraje(BaseModel):
    codigo: str
    descripcion: str
    cantidad: float
    unidad: Literal["u", "par", "m", "barra"]


class DisenoInvalido(Exception):
    def __init__(self, problemas: list[Problema]):
        self.problemas = problemas
        super().__init__("; ".join(p.mensaje for p in problemas))
