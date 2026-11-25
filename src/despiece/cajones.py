"""Cajones con correderas: regla de ancho y largo según el modelo de corredera."""
from src.catalogo.modelos import Herraje
from src.despiece.metodo import Metodo
from src.despiece.modelos import DisenoInvalido, Pieza, Problema


def _regla(corredera: Herraje):
    if corredera.regla_corredera is None:
        raise DisenoInvalido([Problema(
            codigo="herraje_faltante", severidad="error",
            mensaje=f"El herraje {corredera.codigo} no tiene regla de corredera.")])
    return corredera.regla_corredera


def ancho_caja_exterior(ancho_interior: float, corredera: Herraje) -> float:
    r = _regla(corredera)
    if r.modo == "juego_lateral":
        return ancho_interior - 2 * r.valor_mm
    return ancho_interior - r.valor_mm


def elegir_largo_corredera(profundidad_util: float, corredera: Herraje) -> int:
    """Mayor largo nominal que entra en la profundidad útil."""
    entran = [l for l in _regla(corredera).largos_mm if l <= profundidad_util]
    if not entran:
        raise DisenoInvalido([Problema(
            codigo="corredera_no_entra", severidad="error",
            mensaje=f"No hay corredera {corredera.codigo} que entre en {profundidad_util:g} mm de profundidad útil.")])
    return max(entran)


def generar_cajones(ancho_interior: float, profundidad_util: float, alturas_frentes: list[float],
                    ancho_frente: float, corredera: Herraje, metodo: Metodo,
                    material_cuerpo: str, material_frente: str,
                    material_fondo: str | None = None) -> list[Pieza]:
    """Frente visible + caja (2 laterales, frente y contrafrente, fondo ranurado) por cajón.

    material_fondo: material del fondo del cajón; por defecto material_cuerpo.
    """
    e = metodo.espesor_placa
    largo = elegir_largo_corredera(profundidad_util, corredera)
    caja_ext = ancho_caja_exterior(ancho_interior, corredera)
    pen = 2 * metodo.fondo_cajon_penetracion_mm
    mat_fondo = material_fondo or material_cuerpo
    piezas: list[Pieza] = []
    for alto in alturas_frentes:
        alto_caja = alto - metodo.alto_caja_menos_frente_mm
        piezas += [
            Pieza(designacion="frente cajón", cantidad=1, largo_final=ancho_frente, ancho_final=alto,
                  espesor=e, material=material_frente,
                  canto_l1=True, canto_l2=True, canto_a1=True, canto_a2=True),
            Pieza(designacion="lateral cajón", cantidad=2, largo_final=largo, ancho_final=alto_caja,
                  espesor=e, material=material_cuerpo),
            Pieza(designacion="frente interior cajón", cantidad=2, largo_final=caja_ext - 2 * e,
                  ancho_final=alto_caja, espesor=e, material=material_cuerpo),
            Pieza(designacion="fondo cajón", cantidad=1, largo_final=caja_ext - 2 * e + pen,
                  ancho_final=largo - 2 * e + pen, espesor=metodo.fondo_cajon_espesor, material=mat_fondo),
        ]
    return piezas
