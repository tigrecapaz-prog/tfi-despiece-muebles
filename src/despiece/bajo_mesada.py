"""Generador de despiece de bajo mesada (casco, puertas, estante, zócalo)."""
from src.catalogo.modelos import Herraje
from src.despiece.especs import EspecBajoMesada, ModuloBajo
from src.despiece.metodo import Metodo
from src.despiece.modelos import Pieza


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


def _modulo(espec: EspecBajoMesada, mod: ModuloBajo, metodo: Metodo) -> list[Pieza]:
    if mod.frente == "cajones":
        raise NotImplementedError("Módulos con cajones: se implementan en la Tarea 4")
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
        pz("travesaño frontal", 1, interior, metodo.travesano_frontal_mm),
    ]
    if espec.con_fondo:
        piezas.append(pz("fondo", 1, H, W, mat=espec.material_fondo, esp=metodo.espesor_fondo))
    n = mod.n_puertas
    if n > 0:
        ancho_puerta = (W - luz - luz * (n - 1)) / n
        piezas.append(pz("puerta", n, H - luz, ancho_puerta, mat=espec.material_frentes,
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
        piezas.extend(_modulo(espec, mod, metodo))
    return _agrupar(piezas)
