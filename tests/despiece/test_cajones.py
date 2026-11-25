import pytest

from src.despiece.bajo_mesada import generar_bajo_mesada
from src.despiece.cajones import ancho_caja_exterior, elegir_largo_corredera
from src.despiece.especs import EspecBajoMesada, ModuloBajo
from src.despiece.metodo import cargar_metodo
from src.despiece.modelos import DisenoInvalido


def _espec(corredera="TEL-GEN"):
    return EspecBajoMesada(tipo="bajo_mesada", ancho_total=600, alto_total=900, profundidad=600,
        material_cuerpo="BL", material_frentes="BL",
        modulos=[ModuloBajo(ancho=600, frente="cajones", alturas_cajones=[298, 298, 198], corredera=corredera)])


def test_modulo_600_tres_cajones_telescopica(cat):
    ps = generar_bajo_mesada(_espec(), cargar_metodo("bajo_mesada"), {"TEL-GEN": cat.obtener_herraje("TEL-GEN")})
    dims = sorted((p.designacion, p.cantidad, p.largo_final, p.ancho_final) for p in ps if "cajón" in p.designacion)
    assert ("frente cajón", 2, 598, 298) in dims and ("frente cajón", 1, 598, 198) in dims
    assert ("lateral cajón", 4, 550, 278) in dims and ("lateral cajón", 2, 550, 178) in dims
    assert ("frente interior cajón", 4, 502, 278) in dims          # frente + contrafrente
    assert ("fondo cajón", 3, 510, 522) in dims


def test_ancho_caja_segun_corredera(cat):
    assert ancho_caja_exterior(564, cat.obtener_herraje("TEL-GEN")) == 538
    assert ancho_caja_exterior(564, cat.obtener_herraje("HET-QUADRO-V6")) == 543
    assert ancho_caja_exterior(564, cat.obtener_herraje("HAF-MATRIX-S")) == 489   # ejemplo Häfele 8.31


def test_corredera_no_entra(cat):
    with pytest.raises(DisenoInvalido) as e:
        elegir_largo_corredera(240, cat.obtener_herraje("TEL-GEN"))
    assert e.value.problemas[0].codigo == "corredera_no_entra"


def test_herraje_faltante():
    with pytest.raises(DisenoInvalido) as e:
        generar_bajo_mesada(_espec(), cargar_metodo("bajo_mesada"), {})
    assert e.value.problemas[0].codigo == "herraje_faltante"
