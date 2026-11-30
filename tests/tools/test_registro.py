import json
from pathlib import Path

import pytest

from src.catalogo.repositorio import CatalogoLocal
from src.tools.catalogo_mcp import CatalogoLocalAsync
from pydantic import BaseModel

from src.catalogo.repositorio import CatalogoError
from src.tools.contratos import ResultadoTool, ToolSpec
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
    assert not r.ok and "no es factible" in r.error and "corredera" in r.error.lower()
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
    assert not r.ok and "gigante" in r.error and "no entra" in r.error


async def test_buscar_cantos(reg):
    r = await reg.execute("buscar_catalogo", {"tipo": "cantos", "filtros": {}}, TODAS)
    assert r.ok and r.datos and "color" in r.datos[0]
    r = await reg.execute("buscar_catalogo", {"tipo": "cantos", "filtros": {"foo": 1}}, TODAS)
    assert not r.ok


class _Nada(BaseModel):
    pass


async def test_excepcion_inesperada_no_escapa(reg):
    async def roto(_):
        raise KeyError("boom")
    reg.register(ToolSpec("roto", "x", _Nada, roto))
    r = await reg.execute("roto", {}, ["roto"])
    assert not r.ok and "Error interno" in r.error and "roto" in r.error


class _CatRoto(CatalogoLocalAsync):
    async def obtener_herraje(self, codigo):
        raise CatalogoError("servidor caído")


async def test_error_de_catalogo_no_se_oculta_como_herraje_faltante():
    r = crear_registro(_CatRoto(CatalogoLocal(Path("data/catalogo"))))
    res = await r.execute("validar_diseno", {"espec": espec_bajo()}, TODAS)
    assert not res.ok and "servidor caído" in res.error


async def test_codigo_inexistente_sigue_siendo_herraje_faltante(reg):
    e = espec_bajo(modulos=[dict(ancho=800, frente="cajones", alturas_cajones=[200], corredera="NO-EXISTE")])
    res = await reg.execute("validar_diseno", {"espec": e}, TODAS)
    assert res.ok and any(p["codigo"] == "herraje_faltante" for p in res.datos)


MADERA = "097NORMDF18"  # familia madera, tiene_veta true
LISO = "180TXTMDF18"


async def test_piezas_heredan_la_veta_de_su_placa(reg):
    spec = espec_bajo(material_cuerpo=MADERA, material_frentes=LISO)
    cd = await reg.execute("calcular_despiece", {"espec": spec}, TODAS)
    assert cd.ok, cd.error
    piezas = cd.datos["piezas"]
    cuerpo = [p for p in piezas if p["material"] == MADERA]
    frentes = [p for p in piezas if p["material"] == LISO]
    assert cuerpo and frentes
    assert all(p["veta"] is True for p in cuerpo)
    assert all(p["veta"] is False for p in frentes)

    r = await reg.execute("optimizar_corte", {"piezas": piezas}, TODAS)
    assert r.ok, r.error
    for placa in r.datos["placas"]:
        if placa["material"] == MADERA:
            assert placa["ubicaciones"]
            assert not any(u["rotada"] for u in placa["ubicaciones"])

    x = await reg.execute("exportar_planilla", {"piezas": piezas}, TODAS)
    filas = x.datos["planilla_csv"].splitlines()
    assert any(MADERA in f and "sí" in f for f in filas)


# --------------------------------------------------------------- A: validación antes de aprobar
def _codigos(res):
    assert res.ok, res.error
    return {p["codigo"]: p for p in res.datos}


async def test_placa_faltante_se_detecta_al_validar_y_al_calcular(reg):
    e = espec_bajo(material_frentes="NO-EXISTE")
    c = _codigos(await reg.execute("validar_diseno", {"espec": e}, TODAS))
    assert c["placa_faltante"]["severidad"] == "error" and "NO-EXISTE" in c["placa_faltante"]["mensaje"]
    r = await reg.execute("calcular_despiece", {"espec": e}, TODAS)
    assert not r.ok and "NO-EXISTE" in r.error


async def test_placa_de_fondo_faltante(reg):
    c = _codigos(await reg.execute("validar_diseno", {"espec": espec_bajo(material_fondo="FONDO-X")}, TODAS))
    assert "FONDO-X" in c["placa_faltante"]["mensaje"]
    # Sin fondo ni cajones el material de fondo no se usa: no se exige.
    c = _codigos(await reg.execute("validar_diseno", {"espec": espec_bajo(
        material_fondo="FONDO-X", con_fondo=False)}, TODAS))
    assert "placa_faltante" not in c


async def test_pieza_que_no_entra_en_la_placa_se_detecta_al_validar(reg):
    e = espec_bajo(alto_total=3000)  # laterales de 2900 mm: la placa útil mide 2730
    res = await reg.execute("validar_diseno", {"espec": e}, TODAS)
    no_entran = [p for p in res.datos if p["codigo"] == "pieza_no_entra"]
    lateral = [p for p in no_entran if "pieza lateral " in p["mensaje"]][0]
    assert lateral["severidad"] == "error" and "no entra" in lateral["mensaje"]
    assert "2730 x 1810" in lateral["mensaje"]
    r = await reg.execute("calcular_despiece", {"espec": e}, TODAS)
    assert not r.ok and "no entra" in r.error


async def test_pieza_que_solo_entra_rotada_no_entra_con_veta(reg):
    # Laterales de 800 x 1900: sólo entran girados, y con veta no se puede.
    c = _codigos(await reg.execute("validar_diseno", {"espec": espec_bajo(
        profundidad=1900, material_cuerpo=MADERA)}, TODAS))
    assert "veta" in c["pieza_no_entra"]["mensaje"]
    c = _codigos(await reg.execute("validar_diseno", {"espec": espec_bajo(profundidad=1900)}, TODAS))
    assert "pieza_no_entra" not in c


async def test_medida_minima_se_informa_sin_romper(reg):
    e = espec_bajo(modulos=[dict(ancho=800, frente="cajones", alturas_cajones=[70, 300],
                                 corredera="TEL-GEN")])
    c = _codigos(await reg.execute("validar_diseno", {"espec": e}, TODAS))
    assert c["medida_minima"]["severidad"] == "error" and "70" in c["medida_minima"]["mensaje"]
    r = await reg.execute("calcular_despiece", {"espec": e}, TODAS)
    assert not r.ok and "no es factible" in r.error


async def test_puertas_sin_bisagra_usan_la_superpuesta(reg):
    e = espec_bajo(modulos=[dict(ancho=800, frente="puertas", n_puertas=2)])
    assert _codigos(await reg.execute("validar_diseno", {"espec": e}, TODAS)) == {}
    r = await reg.execute("calcular_despiece", {"espec": e}, TODAS)
    assert r.ok, r.error
    assert {h["codigo"]: h["cantidad"] for h in r.datos["herrajes"]} == {"BIS-35-SUP": 4}
    placard = dict(tipo="placard", ancho_total=900, alto_total=2400, profundidad=600,
                   puertas="batientes", n_hojas=2, material_cuerpo=LISO, material_frentes=LISO)
    r = await reg.execute("calcular_despiece", {"espec": placard}, TODAS)
    assert r.ok, r.error
    assert any(h["codigo"] == "BIS-35-SUP" for h in r.datos["herrajes"])


async def test_bisagra_inexistente_es_herraje_faltante_al_validar(reg):
    e = espec_bajo(modulos=[dict(ancho=800, frente="puertas", n_puertas=2, bisagra="BIS-X")])
    c = _codigos(await reg.execute("validar_diseno", {"espec": e}, TODAS))
    assert "BIS-X" in c["herraje_faltante"]["mensaje"]


async def test_corredera_sigue_siendo_obligatoria(reg):
    e = espec_bajo(modulos=[dict(ancho=800, frente="cajones", alturas_cajones=[200])])
    c = _codigos(await reg.execute("validar_diseno", {"espec": e}, TODAS))
    assert c["herraje_faltante"]["severidad"] == "error"


# --------------------------------------------------------------- B: el LLM no calcula medidas
def _puerta(**kw):
    return {"frente": "puertas", "n_puertas": 1, **kw}


async def test_anchos_de_modulo_vacios_se_reparten_y_acepta_unidades(reg):
    e = espec_bajo(ancho_total="1,2 m", alto_total="90 cm", profundidad="600 mm",
                   modulos=[_puerta(), _puerta()])
    r = await reg.execute("calcular_despiece", {"espec": e}, TODAS)
    assert r.ok, r.error
    assert [m["ancho"] for m in r.datos["espec"]["modulos"]] == [600, 600]
    pisos = [p for p in r.datos["piezas"] if p["designacion"] == "piso"]
    assert pisos[0]["cantidad"] == 2 and pisos[0]["largo_final"] == 564


async def test_anchos_mezclados_reparten_el_resto(reg):
    e = espec_bajo(ancho_total=1500, modulos=[_puerta(ancho="60 cm"), _puerta(), _puerta()])
    r = await reg.execute("calcular_despiece", {"espec": e}, TODAS)
    assert r.ok, r.error
    assert [m["ancho"] for m in r.datos["espec"]["modulos"]] == [600, 450, 450]


async def test_anchos_repartidos_siguen_validandose(reg):
    c = _codigos(await reg.execute("validar_diseno", {"espec": espec_bajo(
        ancho_total=1000, modulos=[_puerta(n_puertas=2)])}, TODAS))
    assert c["modulo_muy_ancho"]["severidad"] == "error"
    c = _codigos(await reg.execute("validar_diseno", {"espec": espec_bajo(
        ancho_total=800, modulos=[_puerta(ancho=800), _puerta()])}, TODAS))
    assert c["anchos_no_suman"]["severidad"] == "error"


# --------------------------------------------------------------- F: colores y nombres de placa
@pytest.mark.parametrize("ambiente,estilo", [("bano", "Nórdico"), ("baño", "nordico"),
                                             ("Cocina", "cálido"), ("dormitorio", "CLASICO")])
async def test_sugerir_colores_normaliza_acentos(reg, ambiente, estilo):
    r = await reg.execute("sugerir_colores", {"ambiente": ambiente, "estilo": estilo}, TODAS)
    assert r.ok and r.datos, r.error


async def test_sugerir_colores_rechaza_lo_que_no_esta_en_las_reglas(reg):
    r = await reg.execute("sugerir_colores", {"ambiente": "garage", "estilo": "nordico"}, TODAS)
    assert not r.ok and "ambiente" in r.error
    esquema = reg.describe(["sugerir_colores"])[0]["parameters_schema"]
    assert "baño" in json.dumps(esquema, ensure_ascii=False)


async def test_calcular_despiece_devuelve_nombres_de_placa(reg):
    r = await reg.execute("calcular_despiece", {"espec": espec_bajo()}, TODAS)
    assert r.datos["placas"]["180TXTMDF18"] == "Almendra"


def test_el_llm_ve_la_estructura_completa_de_la_espec():
    """Con `espec: dict` a secas el modelo inventaba la forma (p. ej. módulos como textos)."""
    import json as _json
    from src.tools.registro import crear_registro
    from src.tools.catalogo_mcp import CatalogoLocalAsync
    from src.catalogo.repositorio import CatalogoLocal
    from pathlib import Path as _Path

    reg = crear_registro(CatalogoLocalAsync(CatalogoLocal(_Path("data/catalogo"))))
    (d,) = reg.describe(["calcular_despiece"])
    esquema = _json.dumps(d["parameters_schema"], ensure_ascii=False)
    assert "$ref" not in esquema                       # sin referencias: el LLM lo lee entero
    for campo in ("modulos", "n_puertas", "alturas_cajones", "cuerpos", "n_hojas", "material_cuerpo"):
        assert campo in esquema
    espec = d["parameters_schema"]["properties"]["espec"]
    variantes = espec["anyOf"] if "anyOf" in espec else espec["oneOf"]
    bajo = next(v for v in variantes if "modulos" in v.get("properties", {}))
    assert bajo["properties"]["modulos"]["items"]["type"] == "object"
    # las medidas admiten número (mm) o texto con unidad, para no forzar al LLM a convertir
    assert {"type": "string"} in bajo["properties"]["ancho_total"]["anyOf"]
