import pytest

from src.despiece.especs import CuerpoPlacard, EspecPlacard
from src.despiece.metodo import Metodo, cargar_metodo
from src.despiece.modelos import DisenoInvalido
from src.despiece.placard import cantidad_cuerpos, generar_placard


def _h(cat):
    return {c: cat.obtener_herraje(c) for c in ("KIT-CORR-GEN", "TEL-GEN")}


def test_placard_1800_corredizas_con_baulera(cat):
    espec = EspecPlacard(tipo="placard", ancho_total=1800, alto_total=2600, profundidad=560,
        puertas="corredizas", n_hojas=2, kit_corrediza="KIT-CORR-GEN", material_cuerpo="BL", material_frentes="BL",
        cuerpos=[CuerpoPlacard(estantes=3), CuerpoPlacard(barral=True, alturas_cajones=[150, 150], corredera="TEL-GEN")])
    ps = {p.designacion: p for p in generar_placard(espec, cargar_metodo("placard"), _h(cat))}
    def m(n): p = ps[n]; return (p.cantidad, p.largo_final, p.ancho_final)
    assert m("tapa superior") == (1, 1800, 560)
    assert m("lateral") == (2, 2582, 560)
    assert m("divisor") == (1, 2582, 480)
    assert m("piso baulera") == (2, 873, 480)
    assert m("estante") == (3, 873, 480)
    assert m("hoja corrediza") == (2, 2552, 899.5)
    assert ps["lateral cajón"].largo_final == 450
    assert "fondo" not in ps and "zócalo" not in ps and "techo" not in ps


def test_cantidad_de_cuerpos():
    assert cantidad_cuerpos(1800, Metodo()) == 2 and cantidad_cuerpos(900, Metodo()) == 1


def test_placard_batientes_sin_baulera_con_piso(cat):
    espec = EspecPlacard(tipo="placard", ancho_total=1800, alto_total=2400, profundidad=560,
        puertas="batientes", n_hojas=4, bisagra="BIS-35-SUP", baulera=False, piso=True,
        material_cuerpo="BL", material_frentes="BL")
    ps = {p.designacion: p for p in generar_placard(espec, cargar_metodo("placard"), {})}
    def m(n): p = ps[n]; return (p.cantidad, p.largo_final, p.ancho_final)
    assert m("lateral") == (2, 2400, 560)
    assert m("techo") == (1, 1764, 560)
    # El divisor apoya en el piso, entre los pisos inferiores de cada cuerpo: H - e.
    assert m("divisor") == (1, 2400 - 18, 560)
    assert m("piso inferior") == (2, 873, 560)
    assert ps["puerta"].largo_final == 2398 and ps["puerta"].ancho_final == (1800 - 2 - 6) / 4
    assert "tapa superior" not in ps and "piso baulera" not in ps


def test_cuerpos_no_coinciden(cat):
    espec = EspecPlacard(tipo="placard", ancho_total=1800, alto_total=2600, profundidad=560,
        puertas="batientes", n_hojas=2, material_cuerpo="BL", material_frentes="BL",
        cuerpos=[CuerpoPlacard()])
    with pytest.raises(DisenoInvalido) as ei:
        generar_placard(espec, cargar_metodo("placard"), {})
    assert ei.value.problemas[0].codigo == "cuerpos_no_coinciden"


def test_cajon_sin_corredera(cat):
    espec = EspecPlacard(tipo="placard", ancho_total=900, alto_total=2600, profundidad=560,
        puertas="batientes", n_hojas=2, material_cuerpo="BL", material_frentes="BL",
        cuerpos=[CuerpoPlacard(alturas_cajones=[150])])
    with pytest.raises(DisenoInvalido) as ei:
        generar_placard(espec, cargar_metodo("placard"), {})
    assert ei.value.problemas[0].codigo == "herraje_faltante"
