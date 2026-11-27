"""Generador de despiece de placard (corredizas y batientes). Sin fondo ni zócalo."""
import math

from src.catalogo.modelos import Herraje
from src.despiece.agrupar import agrupar
from src.despiece.cajones import generar_cajones
from src.despiece.especs import EspecPlacard
from src.despiece.metodo import Metodo
from src.despiece.modelos import DisenoInvalido, Pieza, Problema


def cantidad_cuerpos(ancho_total: float, metodo: Metodo) -> int:
    e = metodo.espesor_placa
    return max(1, math.ceil((ancho_total - e) / (metodo.luz_max_estante_mm + e) - 1e-9))


def luz_cuerpo(espec: EspecPlacard, metodo: Metodo, n: int) -> float:
    e = metodo.espesor_placa
    return (espec.ancho_total - 2 * e - (n - 1) * e) / n


def profundidad_interior(espec: EspecPlacard, metodo: Metodo) -> float:
    corredizas = espec.puertas == "corredizas"
    return espec.profundidad - metodo.reserva_corredizas_mm if corredizas else espec.profundidad


def alto_puerta_batiente(espec: EspecPlacard) -> float:
    return espec.alto_total - 2


def _error(codigo: str, mensaje: str) -> DisenoInvalido:
    return DisenoInvalido([Problema(codigo=codigo, severidad="error", mensaje=mensaje)])


def generar_placard(espec: EspecPlacard, metodo: Metodo, herrajes: dict[str, Herraje]) -> list[Pieza]:
    from src.despiece.especs import CuerpoPlacard

    e = metodo.espesor_placa
    W, H, D = espec.ancho_total, espec.alto_total, espec.profundidad
    if espec.n_hojas < 1:
        raise _error("puertas_sin_cantidad", "El placard necesita al menos una hoja de puerta.")
    n = cantidad_cuerpos(W, metodo)
    cuerpos = espec.cuerpos or [CuerpoPlacard() for _ in range(n)]
    if len(cuerpos) != n:
        raise _error("cuerpos_no_coinciden",
                     f"Un placard de {W:g} mm lleva {n} cuerpos y se indicaron {len(cuerpos)}.")
    corredizas = espec.puertas == "corredizas"
    D_int = profundidad_interior(espec, metodo)
    luz = luz_cuerpo(espec, metodo, n)
    kit = None
    if corredizas:
        kit = herrajes.get(espec.kit_corrediza or "")
        if kit is None or kit.regla_corrediza is None:
            raise _error("herraje_faltante", f"Falta el kit de puertas corredizas {espec.kit_corrediza!r}.")

    def pz(des, cant, largo, ancho, mat=espec.material_cuerpo, **cantos):
        return Pieza(designacion=des, cantidad=cant, largo_final=largo, ancho_final=ancho,
                     espesor=e, material=mat, **cantos)

    cuatro = dict(canto_l1=True, canto_l2=True, canto_a1=True, canto_a2=True)
    piezas: list[Pieza] = []
    if espec.baulera:
        piezas += [pz("tapa superior", 1, W, D, canto_l1=True), pz("lateral", 2, H - e, D, canto_l1=True)]
    else:
        piezas += [pz("lateral", 2, H, D, canto_l1=True), pz("techo", 1, W - 2 * e, D)]
    if n > 1:
        # Entre la tapa (o el techo) y el piso del hueco; con piso inferior, el divisor apoya en el
        # piso entre los pisos de cada cuerpo (misma convención "entre laterales").
        piezas.append(pz("divisor", n - 1, H - e, D_int, canto_l1=True))
    for c in cuerpos:
        if espec.baulera:
            piezas.append(pz("piso baulera", 1, luz, D_int, canto_l1=True))
        if espec.piso:
            piezas.append(pz("piso inferior", 1, luz, D_int, canto_l1=True))
        if c.estantes:
            piezas.append(pz("estante", c.estantes, luz, D_int, canto_l1=True))
        if c.alturas_cajones:
            corr = herrajes.get(c.corredera or "")
            if corr is None:
                raise _error("herraje_faltante",
                             f"Falta la corredera {c.corredera!r} para el cuerpo con cajones."
                             if c.corredera else "El cuerpo con cajones no indica corredera.")
            piezas += generar_cajones(
                ancho_interior=luz, profundidad_util=D_int - metodo.margen_corredera_mm,
                alturas_frentes=list(c.alturas_cajones),
                ancho_frente=luz - 2 * metodo.holgura_frente_interior_mm, corredera=corr,
                metodo=metodo, material_cuerpo=espec.material_cuerpo,
                material_frente=espec.material_frentes)
    k = espec.n_hojas
    if corredizas:
        r = kit.regla_corrediza
        # Igual que la puerta batiente: largo = alto, ancho = ancho de hoja (veta vertical).
        piezas.append(pz("hoja corrediza", k, H - e - r.descuento_alto_mm,
                         ((W - 2 * e) + (k - 1) * r.solape_mm) / k, mat=espec.material_frentes, **cuatro))
    else:
        piezas.append(pz("puerta", k, alto_puerta_batiente(espec), (W - 2 - 2 * (k - 1)) / k,
                         mat=espec.material_frentes, **cuatro))
    return agrupar(piezas)
