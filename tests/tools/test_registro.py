from pathlib import Path

import pytest

from src.catalogo.repositorio import CatalogoLocal
from src.tools.catalogo_mcp import CatalogoLocalAsync
from src.tools.contratos import ResultadoTool
from src.tools.registro import crear_registro

TODAS = ["seleccionar_mueble", "buscar_catalogo", "validar_diseno", "calcular_despiece",
         "listar_herrajes", "sugerir_colores", "optimizar_corte", "exportar_planilla"]


@pytest.fixture(scope="module")
def reg():
    return crear_registro(CatalogoLocalAsync(CatalogoLocal(Path("data/catalogo"))))


def espec_bajo(**kw):
    base = dict(tipo="bajo_mesada", ancho_total=800, alto_total=900, profundidad=600,
                material_cuerpo="180TXTMDF18", material_frentes="180TXTMDF18",
                modulos=[dict(ancho=800, frente="puertas", n_puertas=2, estante=True, bisagra="BIS-35-SUP")])
    base.update(kw)
    return base


async def test_calcular_despiece_ocho_tipos_de_pieza(reg):
    r = await reg.execute("calcular_despiece", {"espec": espec_bajo()}, TODAS)
    assert r.ok, r.error
    assert len({p["designacion"] for p in r.datos["piezas"]}) == 8
    assert r.datos["herrajes"] and r.datos["advertencias"] == []


async def test_tool_inexistente_o_no_permitida(reg):
    r = await reg.execute("borrar_todo", {}, TODAS)
    assert isinstance(r, ResultadoTool) and not r.ok and "borrar_todo" in r.error
    r = await reg.execute("calcular_despiece", {"espec": espec_bajo()}, ["buscar_catalogo"])
    assert not r.ok and "permitida" in r.error


async def test_ancho_invalido_nombra_el_campo(reg):
    e = espec_bajo()
    e["modulos"][0]["ancho"] = "abc"
    r = await reg.execute("calcular_despiece", {"espec": e}, TODAS)
    assert not r.ok and "ancho" in r.error


async def test_corredera_no_entra(reg):
    e = espec_bajo(profundidad=240, modulos=[dict(ancho=800, frente="cajones",
                   alturas_cajones=[200, 200], corredera="HAF-MATRIX-S")])
    r = await reg.execute("calcular_despiece", {"espec": e}, TODAS)
    assert not r.ok and "corredera" in r.error.lower()
    r = await reg.execute("validar_diseno", {"espec": e}, TODAS)
    assert r.ok and any(p["codigo"] == "corredera_no_entra" for p in r.datos)


async def test_tipo_desconocido_y_args_invalidos(reg):
    r = await reg.execute("validar_diseno", {"espec": {"tipo": "sillon"}}, TODAS)
    assert not r.ok and "Tipo de mueble desconocido" in r.error
    r = await reg.execute("seleccionar_mueble", {"tipo": "mesa"}, TODAS)
    assert not r.ok and "tipo" in r.error


async def test_seleccionar_y_describe(reg):
    r = await reg.execute("seleccionar_mueble", {"tipo": "vanitory"}, TODAS)
    assert r.datos == {"tipo": "vanitory", "skill": "vanitory"}
    d = reg.describe(TODAS)
    assert [x["name"] for x in d] == TODAS and all(x["description"] and x["parameters_schema"] for x in d)


async def test_herrajes_gola_y_barral(reg):
    e = espec_bajo(tirador="gola_aluminio")
    r = await reg.execute("listar_herrajes", {"espec": e}, TODAS)
    assert r.ok and any(h["codigo"] == "HAF-GOLA-J-126.25.900" for h in r.datos)


async def test_buscar_catalogo_y_colores(reg):
    r = await reg.execute("buscar_catalogo", {"tipo": "placas", "filtros": {"familia": "madera"}}, TODAS)
    assert r.ok and r.datos
    r = await reg.execute("buscar_catalogo", {"tipo": "herrajes", "filtros": {"tipo": "bisagra"}}, TODAS)
    assert r.ok and r.datos
    r = await reg.execute("buscar_catalogo", {"tipo": "placas", "filtros": {"color": "x"}}, TODAS)
    assert not r.ok
    r = await reg.execute("sugerir_colores", {"ambiente": "cocina", "estilo": "nordico"}, TODAS)
    assert r.ok and r.datos and "cuerpo" in r.datos[0]


async def test_optimizar_y_exportar(reg):
    cd = await reg.execute("calcular_despiece", {"espec": espec_bajo()}, TODAS)
    piezas = cd.datos["piezas"]
    r = await reg.execute("optimizar_corte", {"piezas": piezas}, TODAS)
    assert r.ok, r.error
    assert r.datos["placas"] and "resumen" in r.datos
    x = await reg.execute("exportar_planilla", {"piezas": piezas, "herrajes": cd.datos["herrajes"],
                          "resultado": {k: v for k, v in r.datos.items() if k != "resumen"}}, TODAS)
    assert x.ok, x.error
    assert x.datos["planilla_csv"].count("\n") > 1 and x.datos["herrajes_csv"]
    assert x.datos["planos_svg"] and x.datos["planos_svg"][0].startswith("<svg")


async def test_pieza_no_entra(reg):
    p = dict(designacion="gigante", cantidad=1, largo_final=5000, ancho_final=500, espesor=18,
             material="180TXTMDF18")
    r = await reg.execute("optimizar_corte", {"piezas": [p]}, TODAS)
    assert not r.ok and r.error


async def test_buscar_cantos(reg):
    r = await reg.execute("buscar_catalogo", {"tipo": "cantos", "filtros": {}}, TODAS)
    assert r.ok and r.datos and "color" in r.datos[0]
    r = await reg.execute("buscar_catalogo", {"tipo": "cantos", "filtros": {"foo": 1}}, TODAS)
    assert not r.ok
