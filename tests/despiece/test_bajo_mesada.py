import pytest

from src.despiece.bajo_mesada import generar_bajo_mesada
from src.despiece.especs import EspecBajoMesada, ModuloBajo, dividir_en_modulos
from src.despiece.metodo import Metodo, cargar_metodo


def test_modulo_800_dos_puertas_con_estante():
    espec = EspecBajoMesada(tipo="bajo_mesada", ancho_total=800, alto_total=900, profundidad=600,
        material_cuerpo="BL", material_frentes="BL",
        modulos=[ModuloBajo(ancho=800, frente="puertas", n_puertas=2, estante=True, bisagra="BIS-35-SUP")])
    piezas = {p.designacion: p for p in generar_bajo_mesada(espec, cargar_metodo("bajo_mesada"), {})}
    def m(n): p = piezas[n]; return (p.cantidad, p.largo_final, p.ancho_final)
    assert m("lateral") == (2, 800, 600) and piezas["lateral"].canto_l1
    assert m("piso") == (1, 764, 600)
    assert m("travesaño superior") == (2, 764, 80)
    assert m("travesaño frontal") == (1, 764, 40)
    assert m("fondo") == (1, 800, 800) and piezas["fondo"].espesor == 5.5
    assert m("puerta") == (2, 798, 398) and all([piezas["puerta"].canto_l1, piezas["puerta"].canto_a2])
    assert m("estante") == (1, 762, 580)
    assert m("zócalo") == (1, 800, 100)


def test_dividir_en_modulos():
    assert dividir_en_modulos(1800, 900) == [900, 900]
    assert dividir_en_modulos(2000, 900) == pytest.approx([666.67, 666.67, 666.67], abs=0.01)


def test_modulos_iguales_se_agrupan():
    mod = ModuloBajo(ancho=600, frente="puertas", n_puertas=1)
    espec = EspecBajoMesada(tipo="bajo_mesada", ancho_total=1200, alto_total=900, profundidad=600,
        material_cuerpo="BL", material_frentes="BL", modulos=[mod, mod], con_fondo=False)
    piezas = {p.designacion: p for p in generar_bajo_mesada(espec, Metodo(), {})}
    assert piezas["lateral"].cantidad == 4 and piezas["puerta"].cantidad == 2
    assert "fondo" not in piezas and "estante" not in piezas


def test_cajones_pendiente():
    espec = EspecBajoMesada(tipo="bajo_mesada", ancho_total=600, alto_total=900, profundidad=600,
        material_cuerpo="BL", material_frentes="BL",
        modulos=[ModuloBajo(ancho=600, frente="cajones", alturas_cajones=[200, 200])])
    with pytest.raises(NotImplementedError):
        generar_bajo_mesada(espec, Metodo(), {})
