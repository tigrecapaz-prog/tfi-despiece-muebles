from pathlib import Path

import pytest

from src.catalogo.repositorio import CatalogoLocal
from src.tools.colores import Combinacion, sugerir_colores


@pytest.fixture(scope="module")
def cat():
    return CatalogoLocal(Path("data/catalogo"))


def test_colores_nordico_en_cocina_son_productos_reales(cat):
    placas = cat.buscar_placas()
    res = sugerir_colores("cocina", "nordico", placas)
    codigos = {p.codigo for p in placas}
    assert res and all(c.cuerpo in codigos and c.frentes in codigos for c in res)
    assert all(cat.obtener_placa(c.cuerpo).tono == "claro" for c in res)


@pytest.mark.parametrize("amb", ["cocina", "baño", "dormitorio"])
@pytest.mark.parametrize("est", ["nordico", "moderno", "calido", "clasico"])
def test_todas_las_reglas_dan_resultados_deterministas(cat, amb, est):
    placas = cat.buscar_placas()
    res = sugerir_colores(amb, est, placas)
    assert 1 <= len(res) <= 3 and all(isinstance(c, Combinacion) and c.motivo for c in res)
    assert res == sugerir_colores(amb, est, list(reversed(placas)))


def test_desconocidos_devuelven_vacio(cat):
    placas = cat.buscar_placas()
    assert sugerir_colores("garage", "nordico", placas) == []
    assert sugerir_colores("cocina", "punk", placas) == []


def test_max_resultados(cat):
    assert len(sugerir_colores("cocina", "nordico", cat.buscar_placas(), max_resultados=1)) == 1


def test_sin_alternativa_usa_el_mismo_producto(cat):
    una = [p for p in cat.buscar_placas() if p.familia == "liso" and p.tono == "claro"][:1]
    res = sugerir_colores("cocina", "clasico", una)
    assert res == [] or res[0].cuerpo == res[0].frentes
