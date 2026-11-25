from src.despiece.modelos import ItemHerraje, Pieza
from src.optimizador.guillotina import PlacaUsada, ResultadoCorte, Ubicacion
from src.tools.exportar import (
    CABECERA_PLANILLA,
    exportar_herrajes_csv,
    exportar_planilla_csv,
    plano_svg,
    resumen_materiales,
)


def puerta(**kw):
    base = dict(designacion="puerta", cantidad=2, largo_final=798, ancho_final=398, espesor=18, material="BL",
                canto_l1=True, canto_l2=True, canto_a1=True, canto_a2=True)
    base.update(kw)
    return Pieza(**base)


def test_fila_de_puerta():
    csv = exportar_planilla_csv([puerta()], 2)
    cab, fila = csv.splitlines()[:2]
    assert cab == CABECERA_PLANILLA and fila.startswith("1;puerta;2;798;398;794;394;18;BL;sí;sí;sí;sí;")
    assert csv.endswith("\n")


def test_decimales_con_coma_y_veta_y_sin_canto():
    csv = exportar_planilla_csv([puerta(largo_final=899.5, canto_l1=False, veta=True)], 2)
    fila = csv.splitlines()[1]
    assert fila == "1;puerta;2;899,5;398;895,5;396;18;BL;;sí;sí;sí;sí"


def test_herrajes_csv():
    csv = exportar_herrajes_csv([ItemHerraje(codigo="B1", descripcion="Bisagra", cantidad=4, unidad="u"),
                                 ItemHerraje(codigo="G1", descripcion="Guía", cantidad=1.5, unidad="m")])
    assert csv.splitlines() == ["Código;Descripción;Cantidad;Unidad", "B1;Bisagra;4;u", "G1;Guía;1,5;m"]
    assert csv.endswith("\n")


def test_metros_de_canto():
    r = resumen_materiales([puerta()], ResultadoCorte(placas=[], placas_por_material={}, aprovechamiento_global=0))
    assert r["metros_canto"] == 4.78
    assert r["placas_por_material"] == {}


def test_plano_svg_contiene_cada_pieza():
    placa = PlacaUsada(material="BL", numero=1, largo=2750, ancho=1830, aprovechamiento=0.5, ubicaciones=[
        Ubicacion(designacion="puerta <A>&", x=10, y=10, largo=794, ancho=394, rotada=False),
        Ubicacion(designacion="lateral", x=810, y=10, largo=700, ancho=500, rotada=True)])
    svg = plano_svg(placa)
    assert svg.count("<rect") == 3  # contorno + 2 piezas
    assert "puerta &lt;A&gt;&amp;" in svg and "lateral" in svg
    assert "794 × 394" in svg
    assert 'viewBox="0 0 2750 1830"' in svg
    assert "Placa 1 · BL" in svg


def test_formato_numerico_fijo():
    from src.tools.exportar import _num
    assert _num(1234.567) == "1234,57"
    assert _num(1234567.5) == "1234567,5"
    assert _num(0.1 + 0.2) == "0,3"
    assert _num(764.0000001) == "764"
    assert _num(0.00001) == "0"
    import pytest
    with pytest.raises(ValueError):
        _num(float("nan"))


def test_svg_con_punto_decimal():
    import re
    placa = PlacaUsada(material="BL", numero=1, largo=2750, ancho=1830, aprovechamiento=0.1, ubicaciones=[
        Ubicacion(designacion="x", x=10, y=10, largo=795, ancho=395, rotada=False)])
    svg = plano_svg(placa)
    assert 'x="407.5"' in svg  # centro del texto: 10 + 397.5
    assert not re.search(r'="[^"]*,[^"]*"', svg)
    assert "795 × 395" in svg


def test_punto_y_coma_en_designacion_se_entrecomilla():
    csv = exportar_planilla_csv([puerta(designacion="a;b")], 2)
    assert csv.splitlines()[1].startswith('1;"a;b";2;')
