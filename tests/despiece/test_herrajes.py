import pytest

from src.despiece.especs import CuerpoPlacard, EspecBajoMesada, EspecPlacard, ModuloBajo
from src.despiece.herrajes import bisagras_por_puerta, listar_herrajes
from src.despiece.metodo import cargar_metodo
from src.despiece.modelos import DisenoInvalido


def _h(cat):
    return {c: cat.obtener_herraje(c) for c in
            ("BIS-35-SUP", "TEL-GEN", "HAF-GOLA-J-126.25.900", "KIT-CORR-GEN", "BARRAL-OVAL")}


def _bajo(modulos, **kw):
    return EspecBajoMesada(tipo="bajo_mesada", ancho_total=sum(m.ancho for m in modulos), alto_total=900,
                           profundidad=600, material_cuerpo="BL", material_frentes="BL", modulos=modulos, **kw)


def test_bisagras_por_altura():
    assert [bisagras_por_puerta(h) for h in (798, 1200, 1900, 2580)] == [2, 3, 4, 5]


def test_bajo_mesada_dos_puertas_y_tres_cajones(cat):
    espec = _bajo([ModuloBajo(ancho=800, frente="puertas", n_puertas=2, bisagra="BIS-35-SUP"),
                   ModuloBajo(ancho=600, frente="cajones", alturas_cajones=[298, 298, 198], corredera="TEL-GEN")])
    items = {i.codigo: i for i in listar_herrajes(espec, cargar_metodo("bajo_mesada"), _h(cat))}
    assert items["BIS-35-SUP"].cantidad == 4 and items["BIS-35-SUP"].unidad == "u"
    assert items["TEL-GEN"].cantidad == 3 and items["TEL-GEN"].unidad == "par"
    assert "550" in items["TEL-GEN"].descripcion


def test_gola_aluminio_barras_solo_con_tirador_gola_aluminio(cat):
    mods = [ModuloBajo(ancho=900, frente="puertas", n_puertas=2, bisagra="BIS-35-SUP")] * 4
    m = cargar_metodo("bajo_mesada")
    items = {i.codigo: i for i in listar_herrajes(_bajo(mods, tirador="gola_aluminio"), m, _h(cat))}
    g = items["HAF-GOLA-J-126.25.900"]
    assert g.cantidad == 2 and g.unidad == "barra"  # ceil(3600/3000)
    assert "HAF-GOLA-J-126.25.900" not in {i.codigo for i in listar_herrajes(_bajo(mods), m, _h(cat))}


def test_placard_batientes_2580_cinco_por_puerta(cat):
    espec = EspecPlacard(tipo="placard", ancho_total=900, alto_total=2582, profundidad=560,
                         puertas="batientes", n_hojas=2, bisagra="BIS-35-SUP",
                         material_cuerpo="BL", material_frentes="BL")
    items = {i.codigo: i for i in listar_herrajes(espec, cargar_metodo("placard"), _h(cat))}
    assert items["BIS-35-SUP"].cantidad == 10


def test_placard_corredizas_kit_y_barral(cat):
    espec = EspecPlacard(tipo="placard", ancho_total=1800, alto_total=2600, profundidad=560,
        puertas="corredizas", n_hojas=2, kit_corrediza="KIT-CORR-GEN", material_cuerpo="BL", material_frentes="BL",
        cuerpos=[CuerpoPlacard(estantes=3), CuerpoPlacard(barral=True)])
    items = {i.codigo: i for i in listar_herrajes(espec, cargar_metodo("placard"), _h(cat))}
    assert items["KIT-CORR-GEN"].cantidad == 1 and items["KIT-CORR-GEN"].unidad == "u"
    assert items["BARRAL-OVAL"].unidad == "m" and items["BARRAL-OVAL"].cantidad == 0.87


def test_herraje_faltante(cat):
    espec = _bajo([ModuloBajo(ancho=800, frente="puertas", n_puertas=2, bisagra="BIS-35-SUP")])
    with pytest.raises(DisenoInvalido) as e:
        listar_herrajes(espec, cargar_metodo("bajo_mesada"), {})
    assert e.value.problemas[0].codigo == "herraje_faltante"
