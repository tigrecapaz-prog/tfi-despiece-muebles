import pytest

from src.despiece.bajo_mesada import generar_bajo_mesada
from src.despiece.especs import EspecBajoMesada, ModuloBajo
from src.despiece.metodo import cargar_metodo
from src.despiece.modelos import DisenoInvalido


def test_gola_melamina_acorta_puerta_y_reemplaza_travesano():
    espec = EspecBajoMesada(tipo="bajo_mesada", ancho_total=800, alto_total=900, profundidad=600,
        material_cuerpo="BL", material_frentes="BL", tirador="gola_melamina",
        modulos=[ModuloBajo(ancho=800, frente="puertas", n_puertas=2, bisagra="BIS-35-SUP")])
    ps = {p.designacion: p for p in generar_bajo_mesada(espec, cargar_metodo("bajo_mesada"), {})}
    assert (ps["puerta"].largo_final, ps["puerta"].ancho_final) == (736, 398)
    assert (ps["gola vertical"].largo_final, ps["gola vertical"].ancho_final) == (764, 62)
    assert (ps["gola horizontal"].largo_final, ps["gola horizontal"].ancho_final) == (764, 50)
    assert not any([ps["gola vertical"].canto_l1, ps["gola vertical"].canto_a1])
    assert "travesaño frontal" not in ps


def test_vanitory_admite_modulo_de_1200(cat):
    espec = EspecBajoMesada(tipo="vanitory", ancho_total=1200, alto_total=900, profundidad=450,
        material_cuerpo="BL", material_frentes="BL", tirador="gola_melamina",
        modulos=[ModuloBajo(ancho=1200, frente="cajones", alturas_cajones=[280], corredera="TEL-GEN")])
    metodo = cargar_metodo("vanitory")
    assert metodo.ancho_max_modulo_mm == 1200
    ps = {p.designacion: p for p in generar_bajo_mesada(espec, metodo, {"TEL-GEN": cat.obtener_herraje("TEL-GEN")})}
    assert ps["frente cajón"].largo_final == 1198 and ps["frente cajón"].ancho_final == 218
    assert ps["lateral cajón"].ancho_final == 218 - 20


def test_gola_solo_acorta_primer_cajon(cat):
    espec = EspecBajoMesada(tipo="bajo_mesada", ancho_total=600, alto_total=900, profundidad=600,
        material_cuerpo="BL", material_frentes="BL", tirador="gola_melamina",
        modulos=[ModuloBajo(ancho=600, frente="cajones", alturas_cajones=[298, 298], corredera="TEL-GEN")])
    ps = generar_bajo_mesada(espec, cargar_metodo("bajo_mesada"), {"TEL-GEN": cat.obtener_herraje("TEL-GEN")})
    alturas = sorted(p.ancho_final for p in ps if p.designacion == "frente cajón")
    assert alturas == [236, 298]


def test_cajones_sin_corredera_mensaje_claro():
    espec = EspecBajoMesada(tipo="bajo_mesada", ancho_total=600, alto_total=900, profundidad=600,
        material_cuerpo="BL", material_frentes="BL",
        modulos=[ModuloBajo(ancho=600, frente="cajones", alturas_cajones=[298], corredera=None)])
    with pytest.raises(DisenoInvalido) as e:
        generar_bajo_mesada(espec, cargar_metodo("bajo_mesada"), {})
    assert e.value.problemas[0].codigo == "herraje_faltante"
    assert e.value.problemas[0].mensaje == "El módulo con cajones no indica corredera"
