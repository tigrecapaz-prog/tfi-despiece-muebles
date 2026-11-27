"""Optimizador de corte guillotina con veta. Unidades: milímetros.

Se ubican medidas de corte (final menos descuento de canto). Por material,
heurística best-area-fit sobre rectángulos libres con partición guillotina por
el eje más corto. Determinista: orden estable, sin azar.
"""
from pydantic import BaseModel

from src.catalogo.modelos import Placa
from src.despiece.modelos import DisenoInvalido, Pieza, Problema

KERF_MM = 4.0       # ancho de la sierra
REFILADO_MM = 10.0  # se descarta en cada borde de la placa


class Ubicacion(BaseModel):
    designacion: str
    x: float
    y: float
    largo: float
    ancho: float
    rotada: bool


class PlacaUsada(BaseModel):
    material: str
    numero: int
    largo: float
    ancho: float
    ubicaciones: list[Ubicacion]
    aprovechamiento: float


class ResultadoCorte(BaseModel):
    placas: list[PlacaUsada]
    placas_por_material: dict[str, int]
    aprovechamiento_global: float


class PiezaNoEntraError(DisenoInvalido):
    def __init__(self, mensaje: str):
        super().__init__([Problema(codigo="pieza_no_entra", mensaje=mensaje, severidad="error")])


def area_util(placa: Placa, refilado_mm: float = REFILADO_MM) -> tuple[float, float]:
    """Largo y ancho aprovechables de la placa (sin el refilado de los bordes)."""
    return placa.largo - 2 * refilado_mm, placa.ancho - 2 * refilado_mm


def entra_en_placa(largo: float, ancho: float, placa: Placa, veta: bool,
                   refilado_mm: float = REFILADO_MM) -> bool:
    """Si una pieza (medidas de corte) entra sola en la placa; con veta no se puede girar."""
    util_l, util_a = area_util(placa, refilado_mm)
    return any(l <= util_l and a <= util_a
               for l, a, _ in _orientaciones(largo, ancho, placa.tiene_veta and veta))


def mensaje_no_entra(designacion: str, largo: float, ancho: float, placa: Placa, veta: bool,
                     refilado_mm: float = REFILADO_MM) -> str:
    util_l, util_a = area_util(placa, refilado_mm)
    return (f"La pieza {designacion} ({largo:g} x {ancho:g} mm de corte) no entra en la placa "
            f"{placa.codigo}: tamaño útil {util_l:g} x {util_a:g} mm"
            + (" (con veta no se puede rotar)." if placa.tiene_veta and veta else "."))


class _Placa:
    def __init__(self, numero: int, largo: float, ancho: float, refilado: float):
        self.numero = numero
        # rectángulos libres: (x, y, w, h)
        self.libres = [(refilado, refilado, largo - 2 * refilado, ancho - 2 * refilado)]
        self.ubicaciones: list[Ubicacion] = []


def _orientaciones(largo: float, ancho: float, restringida: bool):
    o = [(largo, ancho, False)]
    if not restringida and largo != ancho:
        o.append((ancho, largo, True))
    return o


def _mejor_en(placa: _Placa, orientaciones):
    mejor = None  # (sobrante, idx_rect, orient)
    for i, (_, _, w, h) in enumerate(placa.libres):
        for l, a, rot in orientaciones:
            if l <= w and a <= h:
                sobrante = w * h - l * a
                if mejor is None or sobrante < mejor[0]:
                    mejor = (sobrante, i, (l, a, rot))
    return mejor


def _colocar(placa: _Placa, idx: int, designacion: str, l: float, a: float, rot: bool, kerf: float):
    x, y, w, h = placa.libres.pop(idx)
    placa.ubicaciones.append(Ubicacion(designacion=designacion, x=x, y=y, largo=l, ancho=a, rotada=rot))
    ow, oh = min(l + kerf, w), min(a + kerf, h)
    sw, sh = w - ow, h - oh
    if sw < sh:  # partir por el eje más corto: sobrante derecho acotado a la altura ocupada
        nuevos = [(x + ow, y, sw, oh), (x, y + oh, w, sh)]
    else:
        nuevos = [(x + ow, y, sw, h), (x, y + oh, ow, sh)]
    placa.libres.extend(r for r in nuevos if r[2] > 0 and r[3] > 0)


def optimizar(
    piezas: list[Pieza],
    placas: dict[str, Placa],
    descuento_canto_mm: float = 2,
    kerf_mm: float = KERF_MM,
    refilado_mm: float = REFILADO_MM,
) -> ResultadoCorte:
    por_material: dict[str, list[Pieza]] = {}
    for p in piezas:
        if p.material not in placas:
            raise DisenoInvalido([Problema(
                codigo="placa_faltante",
                mensaje=f"No hay placa definida para el material {p.material} (pieza {p.designacion}).",
                severidad="error")])
        por_material.setdefault(p.material, []).append(p)

    usadas: list[PlacaUsada] = []
    conteo: dict[str, int] = {}
    for material, lista in por_material.items():
        placa = placas[material]
        items = []
        for p in lista:
            l, a = p.largo_corte(descuento_canto_mm), p.ancho_corte(descuento_canto_mm)
            items.extend([(p.designacion, l, a, p.veta)] * p.cantidad)
        items.sort(key=lambda t: (-(t[1] * t[2]), -max(t[1], t[2])))

        abiertas: list[_Placa] = []
        for des, l, a, veta in items:
            ori = _orientaciones(l, a, placa.tiene_veta and veta)
            mejor = None  # (sobrante, placa, idx, orient)
            for pl in abiertas:
                m = _mejor_en(pl, ori)
                if m and (mejor is None or m[0] < mejor[0]):
                    mejor = (m[0], pl, m[1], m[2])
            if mejor is None:
                nueva = _Placa(len(abiertas) + 1, placa.largo, placa.ancho, refilado_mm)
                m = _mejor_en(nueva, ori)
                if m is None:
                    raise PiezaNoEntraError(mensaje_no_entra(des, l, a, placa, veta, refilado_mm))
                abiertas.append(nueva)
                mejor = (m[0], nueva, m[1], m[2])
            _, pl, idx, (ol, oa, rot) = mejor
            _colocar(pl, idx, des, ol, oa, rot, kerf_mm)

        area_placa = placa.largo * placa.ancho
        for pl in abiertas:
            ocupada = sum(u.largo * u.ancho for u in pl.ubicaciones)
            usadas.append(PlacaUsada(
                material=material, numero=pl.numero, largo=placa.largo, ancho=placa.ancho,
                ubicaciones=pl.ubicaciones, aprovechamiento=ocupada / area_placa))
        conteo[material] = len(abiertas)

    total_area = sum(u.largo * u.ancho for pu in usadas for u in pu.ubicaciones)
    area_placas = sum(pu.largo * pu.ancho for pu in usadas)
    return ResultadoCorte(
        placas=usadas, placas_por_material=conteo,
        aprovechamiento_global=total_area / area_placas if area_placas else 0.0)
