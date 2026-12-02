"""Validación de factibilidad: devuelve todos los problemas (errores y advertencias), sin lanzar."""
import math

from src.catalogo.modelos import Herraje, Placa
from src.despiece.bajo_mesada import alto_puerta, profundidad_util_cajon
from src.despiece.cajones import ancho_caja_exterior, elegir_largo_corredera
from src.despiece.especs import EspecBajoMesada, EspecPlacard, repartir_anchos
from src.despiece.metodo import Metodo
from src.despiece.modelos import DisenoInvalido, Pieza, Problema
from src.despiece.placard import alto_puerta_batiente, cantidad_cuerpos
from src.optimizador.guillotina import entra_en_placa, mensaje_no_entra

PROFUNDIDAD_MIN_BARRAL_MM = 580
ANCHO_MAX_PUERTA_BATIENTE_MM = 600
MSG_GOLA_ALUMINIO = ("Con gola de aluminio verificá la altura de frentes y el cajeado con la ficha "
                     "del perfil; el despiece no los descuenta.")
_TOL = 0.01


def _err(codigo: str, mensaje: str) -> Problema:
    return Problema(codigo=codigo, mensaje=mensaje, severidad="error")


def _adv(codigo: str, mensaje: str) -> Problema:
    return Problema(codigo=codigo, mensaje=mensaje, severidad="advertencia")


def _minima(mensaje: str) -> Problema:
    return _err("medida_minima", mensaje)


def _corredera(codigo: str | None, herrajes: dict[str, Herraje]) -> Herraje | None:
    corr = herrajes.get(codigo or "")
    return corr if corr is not None and corr.regla_corredera is not None else None


def _chequear_corredera(codigo: str | None, profundidad_util: float, herrajes: dict[str, Herraje],
                        donde: str) -> list[Problema]:
    if not codigo:
        return [_err("herraje_faltante", f"{donde} lleva cajones pero no indica corredera.")]
    corr = _corredera(codigo, herrajes)
    if corr is None:
        return [_err("herraje_faltante", f"Falta la corredera {codigo!r} en el catálogo ({donde}).")]
    try:
        elegir_largo_corredera(profundidad_util, corr)
    except DisenoInvalido as e:
        return [_err("corredera_no_entra", f"{donde}: {e.problemas[0].mensaje}")]
    return []


def _chequear_cajones(frentes: list[tuple[float, float]], interior: float, codigo: str | None,
                      herrajes: dict[str, Herraje], metodo: Metodo, donde: str) -> list[Problema]:
    """frentes: (alto indicado por el usuario, alto real del frente) por cajón."""
    ps: list[Problema] = []
    minimo = metodo.alto_min_caja_cajon_mm
    bajos = [(dado, real) for dado, real in frentes
             if real - metodo.alto_caja_menos_frente_mm < minimo - _TOL]
    if bajos:
        detalle = ", ".join(f"{dado:g} mm (caja de {real - metodo.alto_caja_menos_frente_mm:g} mm)"
                            for dado, real in bajos)
        ps.append(_minima(f"{donde}: hay frentes de cajón demasiado bajos: {detalle}. La caja del "
                          f"cajón necesita al menos {minimo:g} mm de alto; subí esos frentes."))
    corr = _corredera(codigo, herrajes)
    if corr is not None:
        caja = ancho_caja_exterior(interior, corr) - 2 * metodo.espesor_placa
        if caja < metodo.ancho_min_caja_cajon_mm - _TOL:
            ps.append(_minima(f"{donde}: con la corredera {corr.codigo} la caja del cajón quedaría "
                              f"de {caja:g} mm de ancho interior y el mínimo es "
                              f"{metodo.ancho_min_caja_cajon_mm:g} mm. Hacé el módulo más ancho."))
    return ps


def _chequear_bisagra(codigo: str | None, herrajes: dict[str, Herraje], donde: str) -> list[Problema]:
    # Sin código no hay problema: el registro de tools aplica la bisagra superpuesta por defecto.
    if codigo and codigo not in herrajes:
        return [_err("herraje_faltante", f"Falta la bisagra {codigo!r} en el catálogo ({donde}).")]
    return []


def completar_anchos(espec: EspecBajoMesada) -> list[Problema]:
    """Completa en el espec los módulos sin ancho (reparto igual del resto); el LLM no calcula."""
    anchos = [m.ancho for m in espec.modulos]
    nuevos = repartir_anchos(espec.ancho_total, anchos)
    if nuevos is None:
        dados = sum(a for a in anchos if a is not None)
        faltan = sum(1 for a in anchos if a is None)
        return [_err("anchos_no_suman",
                     f"Los módulos con ancho indicado ya suman {dados:g} mm de los "
                     f"{espec.ancho_total:g} mm del total: no queda lugar para "
                     f"{'el módulo' if faltan == 1 else f'los {faltan} módulos'} sin ancho. "
                     "Revisá los anchos o el ancho total.")]
    for m, a in zip(espec.modulos, nuevos):
        m.ancho = a
    return []


def _anchos(espec: EspecBajoMesada) -> list[Problema]:
    suma = sum(m.ancho for m in espec.modulos)
    dif = espec.ancho_total - suma
    if abs(dif) <= _TOL:
        return []
    if dif > 0:
        return [_err("anchos_no_suman",
                     f"Los módulos suman {suma:g} mm y el ancho total es {espec.ancho_total:g} mm: "
                     f"faltan {dif:g} mm. Podés agregar un módulo de relleno de {dif:g} mm.")]
    return [_err("anchos_no_suman",
                 f"Los módulos suman {suma:g} mm y el ancho total es {espec.ancho_total:g} mm: "
                 f"sobran {-dif:g} mm. Reducí algún módulo o agrandá el ancho total.")]


# Ningún mueble tiene ancho, alto o fondo total por debajo de esto: un valor menor casi siempre es
# una medida en cm copiada sin unidad ("57 de fondo" → "57" = 57 mm).
MEDIDA_MINIMA_HUECO_MM = 150
_NOMBRES_HUECO = {"ancho_total": "el ancho", "alto_total": "el alto", "profundidad": "el fondo"}


def _medidas_sospechosas(espec: EspecBajoMesada | EspecPlacard) -> list[Problema]:
    ps = []
    for campo, nombre in _NOMBRES_HUECO.items():
        v = getattr(espec, campo)
        if v < MEDIDA_MINIMA_HUECO_MM:
            ps.append(_err("medida_sospechosa",
                           f"{nombre.capitalize()} quedó en {v:g} mm, muy poco para un mueble. "
                           f"Si quisiste decir {v:g} cm, escribí '{v:g} cm' (siempre con la unidad)."))
    return ps


def completar_alturas_cajones(espec: EspecBajoMesada, metodo: Metodo) -> list[Problema]:
    """Módulos de cajones sin alturas: con n_cajones reparte el alto útil en partes iguales,
    redondeando hacia abajo al mm (modifica el espec); sin cantidad, es un error."""
    alto_util = espec.alto_total - metodo.zocalo_mm
    ps = []
    for i, m in enumerate(espec.modulos, 1):
        if m.frente != "cajones" or m.alturas_cajones:
            continue
        if not m.n_cajones or m.n_cajones < 1:
            ps.append(_err("cajones_sin_cantidad",
                           f"El módulo {i} es de cajones pero no indica cuántos ni sus alturas."))
            continue
        cada = math.floor((alto_util - metodo.luz_frentes_mm * m.n_cajones) / m.n_cajones)
        m.alturas_cajones = [float(cada)] * m.n_cajones
    return ps


def _validar_bajo(espec: EspecBajoMesada, metodo: Metodo, herrajes: dict[str, Herraje]) -> list[Problema]:
    ps = _medidas_sospechosas(espec) or completar_anchos(espec) or completar_alturas_cajones(espec, metodo)
    if ps:
        return ps
    ps = _anchos(espec)
    e = metodo.espesor_placa
    # Las alturas del usuario ya incluyen el hueco de gola (el generador lo resta del primer frente).
    alto_util = espec.alto_total - metodo.zocalo_mm
    hueco = metodo.gola_hueco_mm if espec.tirador == "gola_melamina" else 0
    if alto_util <= 0:
        ps.append(_minima(f"El alto total de {espec.alto_total:g} mm no alcanza ni para el zócalo "
                          f"de {metodo.zocalo_mm:g} mm."))
    elif any(m.frente == "puertas" and m.n_puertas > 0 for m in espec.modulos) \
            and alto_puerta(espec, metodo) <= 0:
        ps.append(_minima(f"Con {espec.alto_total:g} mm de alto total las puertas quedarían sin "
                          f"altura ({alto_puerta(espec, metodo):g} mm). Agrandá el alto."))
    if espec.tirador == "gola_aluminio":
        # Sólo se modela como herraje (barras del perfil): frentes y cajeado quedan a verificar.
        ps.append(_adv("gola_aluminio_sin_modelar", MSG_GOLA_ALUMINIO))
    prof_util = profundidad_util_cajon(espec, metodo)
    for i, m in enumerate(espec.modulos, 1):
        donde = f"El módulo {i} ({m.ancho:g} mm)"
        if m.ancho > metodo.ancho_max_modulo_mm + _TOL:
            ps.append(_err("modulo_muy_ancho",
                           f"{donde} supera el máximo de {metodo.ancho_max_modulo_mm:g} mm; dividilo en dos."))
        interior = m.ancho - 2 * e
        if interior <= 0:
            ps.append(_minima(f"{donde} es más angosto que sus dos laterales ({2 * e:g} mm): no le "
                              "queda espacio interior."))
            continue
        if m.frente == "puertas" and m.n_puertas < 1:
            ps.append(_err("puertas_sin_cantidad", f"{donde} es de puertas pero no indica cuántas."))
        elif m.frente == "puertas":
            ancho_p = (m.ancho - metodo.luz_frentes_mm * m.n_puertas) / m.n_puertas
            if ancho_p <= 0:
                ps.append(_minima(f"{donde}: con {m.n_puertas} puertas cada una quedaría de "
                                  f"{ancho_p:g} mm. Poné menos puertas."))
            elif ancho_p > ANCHO_MAX_PUERTA_BATIENTE_MM:
                ps.append(_adv("puerta_batiente_ancha",
                               f"{donde}: cada puerta mide {ancho_p:g} mm; arriba de "
                               f"{ANCHO_MAX_PUERTA_BATIENTE_MM} mm tiende a pandearse. Conviene sumar una puerta."))
            ps += _chequear_bisagra(m.bisagra, herrajes, donde)
        if m.frente == "cajones":
            total = sum(m.alturas_cajones) + metodo.luz_frentes_mm * len(m.alturas_cajones)
            if total > alto_util + _TOL:
                ps.append(_err("frentes_exceden_alto",
                               f"{donde}: los frentes suman {total:g} mm (con luces) y el alto disponible "
                               f"es {alto_util:g} mm."))
            frentes = [(a, a - hueco if j == 0 else a) for j, a in enumerate(m.alturas_cajones)]
            ps += _chequear_corredera(m.corredera, prof_util, herrajes, donde)
            ps += _chequear_cajones(frentes, interior, m.corredera, herrajes, metodo, donde)
    return ps


def _validar_placard(espec: EspecPlacard, metodo: Metodo, herrajes: dict[str, Herraje]) -> list[Problema]:
    ps: list[Problema] = []
    W, H, D = espec.ancho_total, espec.alto_total, espec.profundidad
    e = metodo.espesor_placa
    corredizas = espec.puertas == "corredizas"
    n = cantidad_cuerpos(W, metodo)
    cuerpos = espec.cuerpos
    cant = len(cuerpos) or n
    luz = (W - 2 * e - (cant - 1) * e) / cant
    if luz <= 0:
        return [_minima(f"Un placard de {W:g} mm de ancho es más angosto que sus laterales: no le "
                        "queda espacio interior.")]
    if H - e <= 0:
        return [_minima(f"Un placard de {H:g} mm de alto no tiene altura útil.")]
    if espec.n_hojas < 1:
        ps.append(_err("puertas_sin_cantidad", "El placard necesita al menos una hoja de puerta."))
    elif not corredizas:
        ancho_p = (W - 2 - 2 * (espec.n_hojas - 1)) / espec.n_hojas
        if ancho_p <= 0 or alto_puerta_batiente(espec) <= 0:
            ps.append(_minima(f"Con {espec.n_hojas} puertas cada una quedaría sin tamaño "
                              f"({ancho_p:g} mm de ancho). Poné menos puertas."))
        elif ancho_p > ANCHO_MAX_PUERTA_BATIENTE_MM:
            ps.append(_adv("puerta_batiente_ancha",
                           f"Cada puerta batiente mide {ancho_p:g} mm; arriba de "
                           f"{ANCHO_MAX_PUERTA_BATIENTE_MM} mm tiende a pandearse. Conviene sumar hojas."))
        ps += _chequear_bisagra(espec.bisagra, herrajes, "puertas del placard")
    if corredizas:
        kit = herrajes.get(espec.kit_corrediza or "")
        if kit is None or kit.regla_corrediza is None:
            ps.append(_err("herraje_faltante", f"Falta el kit de puertas corredizas {espec.kit_corrediza!r}."))
        elif H - e - kit.regla_corrediza.descuento_alto_mm <= 0:
            ps.append(_minima(f"Con {H:g} mm de alto las hojas corredizas quedarían sin altura."))
    if cuerpos and len(cuerpos) != n:
        ps.append(_err("cuerpos_no_coinciden",
                       f"Un placard de {W:g} mm lleva {n} cuerpos y se indicaron {len(cuerpos)}."))
    if luz > metodo.luz_max_estante_mm + _TOL:
        ps.append(_adv("estante_largo",
                       f"Los estantes tendrían {luz:g} mm de luz (máximo recomendado "
                       f"{metodo.luz_max_estante_mm:g} mm); se van a combar. Agregá un cuerpo."))
    if D < PROFUNDIDAD_MIN_BARRAL_MM and any(c.barral for c in cuerpos):
        ps.append(_adv("poco_profundo_para_colgar",
                       f"Con {D:g} mm de profundidad la ropa colgada no entra bien; "
                       f"se recomiendan al menos {PROFUNDIDAD_MIN_BARRAL_MM} mm."))
    D_int = D - metodo.reserva_corredizas_mm if corredizas else D
    if D_int <= 0:
        ps.append(_minima(f"Con {D:g} mm de profundidad no queda interior: las puertas corredizas "
                          f"reservan {metodo.reserva_corredizas_mm:g} mm."))
        return ps
    for i, c in enumerate(cuerpos, 1):
        if c.alturas_cajones:
            donde = f"El cuerpo {i}"
            ps += _chequear_corredera(c.corredera, D_int - metodo.margen_corredera_mm, herrajes, donde)
            ps += _chequear_cajones([(a, a) for a in c.alturas_cajones], luz, c.corredera, herrajes,
                                    metodo, donde)
    return ps


def validar(espec: EspecBajoMesada | EspecPlacard, metodo: Metodo,
            herrajes: dict[str, Herraje]) -> list[Problema]:
    """Todos los problemas de factibilidad del diseño; nunca lanza por problemas de diseño.

    En un bajo mesada completa los anchos de módulo faltantes (modifica el espec).
    """
    if isinstance(espec, EspecPlacard):
        return _medidas_sospechosas(espec) or _validar_placard(espec, metodo, herrajes)
    return _validar_bajo(espec, metodo, herrajes)


# ----------------------------------------------------------------------------- placas
_ROLES = {"cuerpo": "el cuerpo", "frentes": "los frentes", "fondo": "el fondo"}


def materiales_del_espec(espec: EspecBajoMesada | EspecPlacard) -> dict[str, list[str]]:
    """Código de placa -> para qué se usa (cuerpo, frentes, fondo)."""
    usos: dict[str, list[str]] = {}
    pares = [("cuerpo", espec.material_cuerpo), ("frentes", espec.material_frentes)]
    if isinstance(espec, EspecBajoMesada) and (
            espec.con_fondo or any(m.frente == "cajones" for m in espec.modulos)):
        pares.append(("fondo", espec.material_fondo))
    for rol, codigo in pares:
        usos.setdefault(codigo, []).append(rol)
    return usos


def chequear_placas(usos: dict[str, list[str]], placas: dict[str, Placa]) -> list[Problema]:
    """placa_faltante por cada material que no está en el catálogo."""
    ps = []
    for codigo, roles in usos.items():
        if codigo not in placas:
            para = " y ".join(_ROLES.get(r, r) for r in roles)
            ps.append(_err("placa_faltante",
                           f"No encontré la placa {codigo!r} en el catálogo (material para {para}). "
                           "Elegí una placa del catálogo."))
    return ps


def chequear_piezas(piezas: list[Pieza], placas: dict[str, Placa], descuento_mm: float) -> list[Problema]:
    """Cada pieza (medida de corte) tiene que entrar sola en el área útil de su placa."""
    ps = []
    for p in piezas:
        placa = placas.get(p.material)
        if placa is None:
            continue  # lo informa chequear_placas
        l, a = p.largo_corte(descuento_mm), p.ancho_corte(descuento_mm)
        if l <= 0 or a <= 0:
            ps.append(_minima(f"La pieza {p.designacion} queda sin tamaño de corte ({l:g} x {a:g} mm) "
                              "al descontar los cantos."))
        elif not entra_en_placa(l, a, placa, p.veta):
            ps.append(_err("pieza_no_entra", mensaje_no_entra(p.designacion, l, a, placa, p.veta)))
    return ps
