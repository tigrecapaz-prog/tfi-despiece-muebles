"""Lista de herrajes a partir de la especificación (medidas reutilizadas de los generadores)."""
import math
from collections import Counter

from src.catalogo.modelos import Herraje
from src.despiece.bajo_mesada import alto_puerta, profundidad_util_cajon
from src.despiece.cajones import elegir_largo_corredera
from src.despiece.especs import EspecBajoMesada, EspecPlacard
from src.despiece.metodo import Metodo
from src.despiece.modelos import DisenoInvalido, ItemHerraje, Problema
from src.despiece.placard import (alto_puerta_batiente, cantidad_cuerpos, luz_cuerpo,
                                  profundidad_interior)


def bisagras_por_puerta(alto: float) -> int:
    if alto <= 900:
        return 2
    if alto <= 1600:
        return 3
    if alto <= 2000:
        return 4
    return 5


def _faltante(mensaje: str) -> DisenoInvalido:
    return DisenoInvalido([Problema(codigo="herraje_faltante", severidad="error", mensaje=mensaje)])


def _obtener(herrajes: dict[str, Herraje], codigo: str | None, que: str) -> Herraje:
    h = herrajes.get(codigo or "")
    if h is None:
        raise _faltante(f"Falta {que} {codigo!r} en el catálogo." if codigo else f"No se indicó {que}.")
    return h


def _por_tipo(herrajes: dict[str, Herraje], tipo: str, que: str) -> Herraje:
    for h in herrajes.values():
        if h.tipo == tipo:
            return h
    raise _faltante(f"Falta {que} en el catálogo.")


def listar_herrajes(espec, metodo: Metodo, herrajes: dict[str, Herraje]) -> list[ItemHerraje]:
    pares: Counter = Counter()      # (codigo, descripcion) -> cantidad de pares
    unidades: Counter = Counter()   # codigo -> cantidad de unidades
    items: list[ItemHerraje] = []

    def corredera(codigo: str | None, profundidad_util: float, cantidad: int):
        c = _obtener(herrajes, codigo, "la corredera")
        largo = elegir_largo_corredera(profundidad_util, c)
        pares[(c.codigo, f"{c.modelo} {largo} mm")] += cantidad

    def bisagras(codigo: str | None, alto: float, puertas: int):
        b = _obtener(herrajes, codigo, "la bisagra")
        unidades[(b.codigo, b.modelo)] += bisagras_por_puerta(alto) * puertas

    if isinstance(espec, EspecBajoMesada):
        prof = profundidad_util_cajon(espec, metodo)
        for m in espec.modulos:
            if m.frente == "cajones":
                corredera(m.corredera, prof, len(m.alturas_cajones))
            if m.n_puertas > 0:
                bisagras(m.bisagra, alto_puerta(espec, metodo), m.n_puertas)
        if espec.tirador == "gola_aluminio":
            g = _por_tipo(herrajes, "gola_aluminio", "la gola de aluminio")
            barras = math.ceil(sum(m.ancho for m in espec.modulos) / g.largo_barra_mm - 1e-9)
            items.append(ItemHerraje(codigo=g.codigo, descripcion=g.modelo, cantidad=barras, unidad="barra"))
    else:
        n = cantidad_cuerpos(espec.ancho_total, metodo)
        cuerpos = espec.cuerpos or [None] * n
        prof = profundidad_interior(espec, metodo) - metodo.margen_corredera_mm
        for c in cuerpos:
            if c is not None and c.alturas_cajones:
                corredera(c.corredera, prof, len(c.alturas_cajones))
        if espec.puertas == "batientes":
            bisagras(espec.bisagra, alto_puerta_batiente(espec), espec.n_hojas)
        else:
            k = _obtener(herrajes, espec.kit_corrediza, "el kit de puertas corredizas")
            unidades[(k.codigo, k.modelo)] += 1
        luces = [luz_cuerpo(espec, metodo, n) for c in cuerpos if c is not None and c.barral]
        if luces:
            b = _por_tipo(herrajes, "barral", "el barral")
            items.append(ItemHerraje(codigo=b.codigo, descripcion=b.modelo,
                                     cantidad=round(sum(luces) / 1000, 2), unidad="m"))

    out = [ItemHerraje(codigo=c, descripcion=d, cantidad=q, unidad="par") for (c, d), q in pares.items()]
    out += [ItemHerraje(codigo=c, descripcion=d, cantidad=q, unidad="u") for (c, d), q in unidades.items()]
    return out + items
