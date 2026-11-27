"""Método de construcción: parámetros configurables por tipo de mueble (mm)."""
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel

_RAIZ_SKILLS = Path(__file__).resolve().parent.parent / "skills"
_CARPETAS = {"bajo_mesada": "bajo-mesada", "vanitory": "vanitory", "placard": "placard"}


class Metodo(BaseModel):
    espesor_placa: float = 18
    descuento_canto_mm: float = 2
    luz_frentes_mm: float = 2
    espesor_fondo: float = 5.5
    fondo_cajon_espesor: float = 5.5
    fondo_cajon_penetracion_mm: float = 4
    zocalo_mm: float = 100
    travesano_superior_mm: float = 80
    travesanos_superiores: int = 2
    travesano_frontal_mm: float = 40
    ancho_max_modulo_mm: float = 900
    luz_max_estante_mm: float = 900
    retiro_estante_mm: float = 20
    holgura_estante_mm: float = 2
    alto_caja_menos_frente_mm: float = 20
    margen_corredera_mm: float = 10
    gola_hueco_mm: float = 62
    gola_tira_horizontal_mm: float = 50
    reserva_corredizas_mm: float = 80
    altura_baulera_mm: float = 450
    holgura_frente_interior_mm: float = 2
    alto_min_caja_cajon_mm: float = 60    # alto mínimo de la caja (frente - alto_caja_menos_frente)
    ancho_min_caja_cajon_mm: float = 100  # ancho interior mínimo de la caja del cajón


def cargar_metodo(tipo: Literal["bajo_mesada", "placard", "vanitory"]) -> Metodo:
    """Lee src/skills/<carpeta>/metodo.yaml; las claves sólo pisan los defaults.

    Si el archivo no existe se usan todos los defaults. El mapping `fuentes`
    documenta el origen de cada regla y no se pasa al modelo.
    """
    if tipo not in _CARPETAS:
        raise ValueError(f"Tipo de mueble desconocido: {tipo!r}")
    ruta = _RAIZ_SKILLS / _CARPETAS[tipo] / "metodo.yaml"
    if not ruta.exists():
        return Metodo()
    datos = yaml.safe_load(ruta.read_text(encoding="utf-8")) or {}
    datos.pop("fuentes", None)
    return Metodo(**datos)
