"""Validación de factibilidad: devuelve todos los problemas (errores y advertencias), sin lanzar."""
from src.catalogo.modelos import Herraje
from src.despiece.cajones import elegir_largo_corredera
from src.despiece.especs import EspecBajoMesada, EspecPlacard
from src.despiece.metodo import Metodo
from src.despiece.modelos import DisenoInvalido, Problema
from src.despiece.placard import cantidad_cuerpos

PROFUNDIDAD_MIN_BARRAL_MM = 580
ANCHO_MAX_PUERTA_BATIENTE_MM = 600
_TOL = 0.01


def _err(codigo: str, mensaje: str) -> Problema:
    return Problema(codigo=codigo, mensaje=mensaje, severidad="error")


def _adv(codigo: str, mensaje: str) -> Problema:
    return Problema(codigo=codigo, mensaje=mensaje, severidad="advertencia")


def _chequear_corredera(codigo: str | None, profundidad_util: float, herrajes: dict[str, Herraje],
                        donde: str) -> list[Problema]:
    if not codigo:
        return [_err("herraje_faltante", f"{donde} lleva cajones pero no indica corredera.")]
    corr = herrajes.get(codigo)
    if corr is None or corr.regla_corredera is None:
        return [_err("herraje_faltante", f"Falta la corredera {codigo!r} en el catálogo ({donde}).")]
    try:
        elegir_largo_corredera(profundidad_util, corr)
    except DisenoInvalido as e:
        return [_err("corredera_no_entra", f"{donde}: {e.problemas[0].mensaje}")]
    return []


def _validar_bajo(espec: EspecBajoMesada, metodo: Metodo, herrajes: dict[str, Herraje]) -> list[Problema]:
    ps: list[Problema] = []
    suma = sum(m.ancho for m in espec.modulos)
    dif = espec.ancho_total - suma
    if abs(dif) > _TOL:
        if dif > 0:
            ps.append(_err("anchos_no_suman",
                           f"Los módulos suman {suma:g} mm y el ancho total es {espec.ancho_total:g} mm: "
                           f"faltan {dif:g} mm. Podés agregar un módulo de relleno de {dif:g} mm."))
        else:
            ps.append(_err("anchos_no_suman",
                           f"Los módulos suman {suma:g} mm y el ancho total es {espec.ancho_total:g} mm: "
                           f"sobran {-dif:g} mm. Reducí algún módulo o agrandá el ancho total."))
    gola = espec.tirador == "gola_melamina"
    alto_util = espec.alto_total - metodo.zocalo_mm - (metodo.gola_hueco_mm if gola else 0)
    fondo = metodo.espesor_fondo if espec.con_fondo else 0
    prof_util = espec.profundidad - fondo - metodo.margen_corredera_mm
    for i, m in enumerate(espec.modulos, 1):
        donde = f"El módulo {i} ({m.ancho:g} mm)"
        if m.ancho > metodo.ancho_max_modulo_mm + _TOL:
            ps.append(_err("modulo_muy_ancho",
                           f"{donde} supera el máximo de {metodo.ancho_max_modulo_mm:g} mm; dividilo en dos."))
        if m.frente == "puertas" and m.n_puertas < 1:
            ps.append(_err("puertas_sin_cantidad", f"{donde} es de puertas pero no indica cuántas."))
        if m.frente == "puertas" and m.n_puertas >= 1:
            ancho_p = (m.ancho - metodo.luz_frentes_mm * m.n_puertas) / m.n_puertas
            if ancho_p > ANCHO_MAX_PUERTA_BATIENTE_MM:
                ps.append(_adv("puerta_batiente_ancha",
                               f"{donde}: cada puerta mide {ancho_p:g} mm; arriba de "
                               f"{ANCHO_MAX_PUERTA_BATIENTE_MM} mm tiende a pandearse. Conviene sumar una puerta."))
        if m.frente == "cajones":
            total = sum(m.alturas_cajones) + metodo.luz_frentes_mm * len(m.alturas_cajones)
            if total > alto_util + _TOL:
                ps.append(_err("frentes_exceden_alto",
                               f"{donde}: los frentes suman {total:g} mm (con luces) y el alto disponible "
                               f"es {alto_util:g} mm."))
            ps += _chequear_corredera(m.corredera, prof_util, herrajes, donde)
    return ps


def _validar_placard(espec: EspecPlacard, metodo: Metodo, herrajes: dict[str, Herraje]) -> list[Problema]:
    ps: list[Problema] = []
    W, D = espec.ancho_total, espec.profundidad
    e = metodo.espesor_placa
    corredizas = espec.puertas == "corredizas"
    if espec.n_hojas < 1:
        ps.append(_err("puertas_sin_cantidad", "El placard necesita al menos una hoja de puerta."))
    elif not corredizas:
        ancho_p = (W - 2 - 2 * (espec.n_hojas - 1)) / espec.n_hojas
        if ancho_p > ANCHO_MAX_PUERTA_BATIENTE_MM:
            ps.append(_adv("puerta_batiente_ancha",
                           f"Cada puerta batiente mide {ancho_p:g} mm; arriba de "
                           f"{ANCHO_MAX_PUERTA_BATIENTE_MM} mm tiende a pandearse. Conviene sumar hojas."))
    if corredizas:
        kit = herrajes.get(espec.kit_corrediza or "")
        if kit is None or kit.regla_corrediza is None:
            ps.append(_err("herraje_faltante", f"Falta el kit de puertas corredizas {espec.kit_corrediza!r}."))
    n = cantidad_cuerpos(W, metodo)
    cuerpos = espec.cuerpos
    if cuerpos and len(cuerpos) != n:
        ps.append(_err("cuerpos_no_coinciden",
                       f"Un placard de {W:g} mm lleva {n} cuerpos y se indicaron {len(cuerpos)}."))
    cant = len(cuerpos) or n
    luz = (W - 2 * e - (cant - 1) * e) / cant
    if luz > metodo.luz_max_estante_mm + _TOL:
        ps.append(_adv("estante_largo",
                       f"Los estantes tendrían {luz:g} mm de luz (máximo recomendado "
                       f"{metodo.luz_max_estante_mm:g} mm); se van a combar. Agregá un cuerpo."))
    if D < PROFUNDIDAD_MIN_BARRAL_MM and any(c.barral for c in cuerpos):
        ps.append(_adv("poco_profundo_para_colgar",
                       f"Con {D:g} mm de profundidad la ropa colgada no entra bien; "
                       f"se recomiendan al menos {PROFUNDIDAD_MIN_BARRAL_MM} mm."))
    D_int = D - metodo.reserva_corredizas_mm if corredizas else D
    for i, c in enumerate(cuerpos, 1):
        if c.alturas_cajones:
            ps += _chequear_corredera(c.corredera, D_int - metodo.margen_corredera_mm, herrajes,
                                      f"El cuerpo {i}")
    return ps


def validar(espec: EspecBajoMesada | EspecPlacard, metodo: Metodo,
            herrajes: dict[str, Herraje]) -> list[Problema]:
    """Todos los problemas de factibilidad del diseño; nunca lanza por problemas de diseño."""
    if isinstance(espec, EspecPlacard):
        return _validar_placard(espec, metodo, herrajes)
    return _validar_bajo(espec, metodo, herrajes)
