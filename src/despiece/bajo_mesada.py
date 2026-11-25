"""Generador de despiece de bajo mesada (casco, puertas, estante, zócalo)."""
from src.catalogo.modelos import Herraje
from src.despiece.cajones import generar_cajones
from src.despiece.especs import EspecBajoMesada, ModuloBajo
from src.despiece.metodo import Metodo
from src.despiece.modelos import DisenoInvalido, Pieza, Problema


def _agrupar(piezas: list[Pieza]) -> list[Pieza]:
    """Suma cantidad de piezas idénticas, conservando el orden de aparición."""
    grupos: dict[str, Pieza] = {}
    for p in piezas:
        clave = p.model_dump_json(exclude={"cantidad"})
        if clave in grupos:
            grupos[clave].cantidad += p.cantidad
        else:
            grupos[clave] = p.model_copy()
    return list(grupos.values())


def _modulo(espec: EspecBajoMesada, mod: ModuloBajo, metodo: Metodo,
            herrajes: dict[str, Herraje]) -> list[Pieza]:
    e = metodo.espesor_placa
    luz = metodo.luz_frentes_mm
    W, D = mod.ancho, espec.profundidad
    H = espec.alto_total - metodo.zocalo_mm
    interior = W - 2 * e
    cuerpo = espec.material_cuerpo

    def pz(des, cant, largo, ancho, mat=cuerpo, esp=e, **cantos):
        return Pieza(designacion=des, cantidad=cant, largo_final=largo, ancho_final=ancho,
                     espesor=esp, material=mat, **cantos)

    piezas = [
        pz("lateral", 2, H, D, canto_l1=True),
        pz("piso", 1, interior, D, canto_l1=True),
        pz("travesaño superior", metodo.travesanos_superiores, interior, metodo.travesano_superior_mm),
    ]
    gola = espec.tirador == "gola_melamina"
    if gola:
        # La gola (tira horizontal + vertical) reemplaza al travesaño frontal.
        piezas += [pz("gola horizontal", 1, interior, metodo.gola_tira_horizontal_mm),
                   pz("gola vertical", 1, interior, metodo.gola_hueco_mm)]
    else:
        piezas.append(pz("travesaño frontal", 1, interior, metodo.travesano_frontal_mm))
    hueco = metodo.gola_hueco_mm if gola else 0
    if espec.con_fondo:
        piezas.append(pz("fondo", 1, H, W, mat=espec.material_fondo, esp=metodo.espesor_fondo))
    if mod.frente == "cajones":
        corredera = herrajes.get(mod.corredera or "")
        if corredera is None:
            raise DisenoInvalido([Problema(
                codigo="herraje_faltante", severidad="error",
                mensaje=(f"Falta la corredera {mod.corredera!r} para el módulo con cajones."
                         if mod.corredera else "El módulo con cajones no indica corredera"))])
        fondo = metodo.espesor_fondo if espec.con_fondo else 0
        piezas += generar_cajones(
            ancho_interior=interior, profundidad_util=D - fondo - metodo.margen_corredera_mm,
            alturas_frentes=[a - hueco if i == 0 else a
                             for i, a in enumerate(mod.alturas_cajones)], ancho_frente=W - luz, corredera=corredera,
            metodo=metodo, material_cuerpo=cuerpo, material_frente=espec.material_frentes,
            material_fondo=espec.material_fondo)
    n = mod.n_puertas
    if n > 0:
        ancho_puerta = (W - luz - luz * (n - 1)) / n
        piezas.append(pz("puerta", n, H - luz - hueco, ancho_puerta, mat=espec.material_frentes,
                         canto_l1=True, canto_l2=True, canto_a1=True, canto_a2=True))
    if mod.estante:
        piezas.append(pz("estante", 1, interior - metodo.holgura_estante_mm,
                         D - metodo.retiro_estante_mm, canto_l1=True))
    piezas.append(pz("zócalo", 1, W, metodo.zocalo_mm))
    return piezas


def generar_bajo_mesada(espec: EspecBajoMesada, metodo: Metodo,
                        herrajes: dict[str, Herraje]) -> list[Pieza]:
    """Despiece del bajo mesada. Las bisagras no se exigen aquí (van a la lista de herrajes)."""
    piezas: list[Pieza] = []
    for mod in espec.modulos:
        piezas.extend(_modulo(espec, mod, metodo, herrajes))
    return _agrupar(piezas)
