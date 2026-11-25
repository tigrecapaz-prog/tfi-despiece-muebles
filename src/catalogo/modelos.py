"""Modelos del catálogo de materiales y herrajes. Unidades: milímetros."""
from typing import Literal

from pydantic import BaseModel


class Placa(BaseModel):
    codigo: str
    proveedor: str
    nombre: str
    linea: str
    textura: str
    espesor: float
    largo: float
    ancho: float
    tiene_veta: bool
    familia: Literal["liso", "madera", "piedra", "fantasia"]
    tono: Literal["claro", "medio", "oscuro"]
    fuente: str


class Canto(BaseModel):
    codigo: str
    espesor: float
    ancho: float
    color: str
    fuente: str


class ReglaCorredera(BaseModel):
    modo: Literal["juego_lateral", "descuento_total"]
    valor_mm: float
    largos_mm: list[int]


class ReglaCorrediza(BaseModel):
    solape_mm: float
    descuento_alto_mm: float


class Herraje(BaseModel):
    codigo: str
    marca: str
    modelo: str
    tipo: Literal["corredera", "bisagra", "gola_aluminio", "kit_corrediza", "barral"]
    regla_corredera: ReglaCorredera | None = None
    regla_corrediza: ReglaCorrediza | None = None
    largo_barra_mm: float | None = None
    stock_ar: bool
    fuente: str
