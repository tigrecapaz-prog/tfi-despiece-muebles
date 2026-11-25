import math

import pytest

from src.catalogo.modelos import Placa
from src.despiece.modelos import DisenoInvalido, Pieza
from src.optimizador.guillotina import PiezaNoEntraError, optimizar


def pz(n, l, a, veta=False, q=1):
    return Pieza(designacion=n, cantidad=q, largo_final=l, ancho_final=a, espesor=18, material="M", veta=veta)


def placa(veta=False):
    return {"M": Placa(codigo="M", proveedor="F", nombre="M", linea="", textura="", espesor=18, largo=2750, ancho=1830, tiene_veta=veta, familia="liso", tono="claro", fuente="t")}


def test_cuatro_piezas_entran_en_una_placa():
    assert optimizar([pz("a", 1360, 900, q=4)], placa()).placas_por_material == {"M": 1}


def test_quinta_pieza_abre_otra_placa():
    assert optimizar([pz("a", 1360, 900, q=5)], placa()).placas_por_material == {"M": 2}


def test_sin_solapes_y_dentro_de_la_placa():
    r = optimizar([pz(f"p{i}", 200 + 37 * i, 150 + 23 * i) for i in range(30)], placa())
    total = 0
    for p in r.placas:
        total += len(p.ubicaciones)
        for u in p.ubicaciones:
            assert u.x >= 10 and u.y >= 10
            assert u.x + u.largo <= p.largo - 10
            assert u.y + u.ancho <= p.ancho - 10
        for i, a in enumerate(p.ubicaciones):
            for b in p.ubicaciones[i + 1:]:
                separados = (a.x + a.largo <= b.x or b.x + b.largo <= a.x
                             or a.y + a.ancho <= b.y or b.y + b.ancho <= a.y)
                assert separados, (a, b)
    assert total == 30


def test_veta_no_rota():
    r = optimizar([pz("v", 1000, 1700, veta=True)], placa(veta=True))
    assert not r.placas[0].ubicaciones[0].rotada


def test_pieza_que_solo_entra_rotada():
    with pytest.raises(PiezaNoEntraError):
        optimizar([pz("v", 1700, 2100, veta=True)], placa(veta=True))
    assert optimizar([pz("v", 1700, 2100)], placa(veta=True)).placas_por_material == {"M": 1}


def test_pieza_mas_grande_que_la_placa():
    with pytest.raises(PiezaNoEntraError) as e:
        optimizar([pz("lateral", 2800, 500)], placa())
    assert "lateral" in str(e.value)
    assert isinstance(e.value, DisenoInvalido)
    assert e.value.problemas[0].codigo == "pieza_no_entra"


def test_placa_faltante():
    with pytest.raises(DisenoInvalido) as e:
        optimizar([pz("a", 100, 100)], {})
    assert e.value.problemas[0].codigo == "placa_faltante"


def test_cota_inferior_por_area():
    piezas = [pz(f"p{i}", 600, 400, q=3) for i in range(10)]
    assert optimizar(piezas, placa()).placas_por_material["M"] >= math.ceil(30 * 600 * 400 / (2730 * 1810))


def test_aprovechamiento_y_determinismo():
    piezas = [pz("a", 1360, 900, q=4)]
    r = optimizar(piezas, placa())
    assert r.placas[0].numero == 1
    assert r.placas[0].aprovechamiento == pytest.approx(4 * 1360 * 900 / (2750 * 1830))
    assert r.aprovechamiento_global == pytest.approx(r.placas[0].aprovechamiento)
    assert optimizar(piezas, placa()) == r


def test_optimizador_ubica_medidas_de_corte():
    p = Pieza(designacion="puerta", cantidad=1, largo_final=798, ancho_final=398, espesor=18, material="M",
              canto_l1=True, canto_l2=True, canto_a1=True, canto_a2=True)
    u = optimizar([p], placa()).placas[0].ubicaciones
    assert len(u) == 1 and sorted((u[0].largo, u[0].ancho)) == [394, 794]
