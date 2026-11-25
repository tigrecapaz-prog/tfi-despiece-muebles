from pathlib import Path

import pytest

from src.catalogo.repositorio import CatalogoError, CatalogoLocal


@pytest.fixture(scope="module")
def cat():
    return CatalogoLocal(Path("data/catalogo"))


def test_placa_faplac_tiene_tamano_del_producto(cat):
    p = cat.obtener_placa("233IMPMDP18")
    assert (p.largo, p.ancho, p.espesor) == (2750, 1830, 18)
    assert p.linea == "Imperial"


def test_filtra_por_veta(cat):
    assert cat.buscar_placas(tiene_veta=True) and all(p.tiene_veta for p in cat.buscar_placas(tiene_veta=True))


def test_hay_al_menos_12_disenos(cat):
    assert len(cat.buscar_placas(espesor=18)) >= 12


def test_fondo_mdf(cat):
    p = cat.obtener_placa("FONDO-MDF-55-BL")
    assert (p.espesor, p.largo, p.ancho) == (5.5, 2600, 1830)


def test_tonos_y_familias_para_colores(cat):
    claros_lisos = [p for p in cat.buscar_placas(familia="liso") if p.tono == "claro"]
    claros_madera = [p for p in cat.buscar_placas(familia="madera") if p.tono == "claro"]
    assert len(claros_lisos) >= 3 and len(claros_madera) >= 2
    tonos = {p.tono for p in cat.buscar_placas()}
    assert {"medio", "oscuro"} <= tonos


def test_busca_por_texto(cat):
    assert any(p.codigo == "233IMPMDP18" for p in cat.buscar_placas(texto="beige"))


def test_regla_telescopica(cat):
    r = cat.obtener_herraje("TEL-GEN").regla_corredera
    assert (r.modo, r.valor_mm, min(r.largos_mm), max(r.largos_mm)) == ("juego_lateral", 13, 250, 550)


def test_reglas_de_otras_correderas(cat):
    assert cat.obtener_herraje("HAF-MATRIX-S").regla_corredera.modo == "descuento_total"
    assert cat.obtener_herraje("HAF-MATRIX-S").regla_corredera.valor_mm == 75
    assert cat.obtener_herraje("HET-QUADRO-V6").regla_corredera.valor_mm == 10.5


def test_kit_corrediza_y_barras(cat):
    k = cat.obtener_herraje("KIT-CORR-GEN").regla_corrediza
    assert (k.solape_mm, k.descuento_alto_mm) == (35, 30)
    assert cat.obtener_herraje("HAF-GOLA-J-126.25.900").largo_barra_mm == 3000
    assert cat.obtener_herraje("BARRAL-OVAL").largo_barra_mm == 3000


def test_buscar_herrajes(cat):
    assert {h.codigo for h in cat.buscar_herrajes("corredera")} >= {"TEL-GEN", "HAF-MATRIX-S", "HET-QUADRO-V6"}
    assert [h.codigo for h in cat.buscar_herrajes("corredera", marca="Hettich")] == ["HET-QUADRO-V6"]
    assert cat.obtener_herraje("BIS-35-SUP").tipo == "bisagra"


def test_cantos(cat):
    cantos = cat.listar_cantos()
    assert {c.espesor for c in cantos} == {0.45, 1, 2}
    assert all(c.ancho == 22 for c in cantos)
    assert cat.listar_cantos(color="Blanco")


def test_codigo_inexistente(cat):
    with pytest.raises(CatalogoError):
        cat.obtener_herraje("NO-EXISTE")
    with pytest.raises(CatalogoError):
        cat.obtener_placa("NO-EXISTE")
