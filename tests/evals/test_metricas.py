import json
from pathlib import Path

import pytest

from evals.metricas import comparar_piezas, espec_contiene, percentil
from evals.run_eval import main
from src.despiece.modelos import Pieza

ESPERADAS = [
    dict(designacion="lateral", cantidad=2, largo=800, ancho=600, cantos=["l1"]),
    dict(designacion="puerta", cantidad=2, largo=798, ancho=398, cantos=["l1", "l2", "a1", "a2"]),
]


def piezas():
    return [Pieza(designacion="lateral", cantidad=2, largo_final=800, ancho_final=600, espesor=18,
                  material="m", canto_l1=True),
            Pieza(designacion="puerta", cantidad=2, largo_final=798, ancho_final=398, espesor=18,
                  material="m", canto_l1=True, canto_l2=True, canto_a1=True, canto_a2=True)]


def test_piezas_identicas_dan_1():
    r = comparar_piezas(piezas(), ESPERADAS)
    assert r["exactitud_piezas"] == 1.0 and r["exactitud_cantos"] == 1.0
    assert r["faltantes"] == [] and r["sobrantes"] == []


def test_medida_a_2_mm_es_faltante():
    obt = piezas()
    obt[0] = obt[0].model_copy(update={"largo_final": 802})
    r = comparar_piezas(obt, ESPERADAS)
    assert r["exactitud_piezas"] < 1
    assert [f["designacion"] for f in r["faltantes"]] == ["lateral"]
    assert [s["designacion"] for s in r["sobrantes"]] == ["lateral"]


def test_pieza_extra_es_sobrante_y_se_marca_en_el_resumen():
    from evals.run_eval import armar_resumen
    obt = piezas() + [Pieza(designacion="espuria", cantidad=1, largo_final=100, ancho_final=50,
                            espesor=18, material="m")]
    r = comparar_piezas(obt, ESPERADAS)
    assert r["exactitud_piezas"] == 1.0
    assert [s["designacion"] for s in r["sobrantes"]] == ["espuria"]
    caso = dict(id="X1", derivado_del_motor=True, calculado=True, exactitud_piezas=1.0,
                exactitud_cantos=1.0, faltantes=[], sobrantes=r["sobrantes"], placas=1, cota=1)
    from evals.run_eval import _bloque
    res = dict(modo="despiece", llm="fake", fecha="2026-01-01", costo_estimado_usd=None,
               despiece=dict(n_casos=1, casos_calculados=1, golden=_bloque([]), regresion=_bloque([caso]),
                             exactitud_piezas=None, exactitud_cantos=None,
                             sobrantes_total=1, casos_con_sobrantes=["X1"],
                             placas_vs_cota=dict(placas=1, cota=1, exceso=0, razon=1.0),
                             errores_tools=dict(fallidas=0, llamadas=1), casos=[caso]))
    assert "X1 (1 sobrantes)" in armar_resumen(res)


def test_tolerancia_de_1_mm_se_acepta():
    obt = piezas()
    obt[0] = obt[0].model_copy(update={"largo_final": 800.9})
    assert comparar_piezas(obt, ESPERADAS)["exactitud_piezas"] == 1.0


def test_canto_distinto_baja_exactitud_cantos():
    obt = piezas()
    obt[0] = obt[0].model_copy(update={"canto_l1": False})
    r = comparar_piezas(obt, ESPERADAS)
    assert r["exactitud_piezas"] == 1.0 and r["exactitud_cantos"] == 0.5


def test_cantidad_distinta_es_faltante():
    obt = piezas()
    obt[1] = obt[1].model_copy(update={"cantidad": 1})
    assert comparar_piezas(obt, ESPERADAS)["exactitud_piezas"] == 0.5


def test_medidas_de_corte_si_se_indican():
    esp = [dict(ESPERADAS[1], largo_corte=794, ancho_corte=394)]
    assert comparar_piezas(piezas()[1:], esp)["exactitud_piezas"] == 1.0
    esp = [dict(ESPERADAS[1], largo_corte=798, ancho_corte=398)]
    assert comparar_piezas(piezas()[1:], esp)["exactitud_piezas"] == 0.0


def test_percentil():
    assert percentil([], 50) is None
    assert percentil([10], 95) == 10
    assert percentil([1, 2, 3, 4, 5], 50) == 3
    assert percentil([1, 2, 3, 4, 5], 95) == pytest.approx(4.8)


def test_espec_contiene_normaliza_unidades():
    obt = dict(tipo="bajo_mesada", ancho_total="80 cm", alto_total=900, profundidad=600,
               modulos=[dict(ancho=800, frente="puertas", n_puertas=2)],
               material_cuerpo="X", material_frentes="X")
    assert espec_contiene(obt, dict(ancho_total=800, modulos=[dict(n_puertas=2)]))
    assert not espec_contiene(obt, dict(ancho_total=900))
    assert not espec_contiene(None, dict(ancho_total=800))


async def test_run_eval_despiece_fake_genera_json(tmp_path, monkeypatch):
    monkeypatch.setenv("TRACES_DIR", str(tmp_path / "trazas"))
    for k in ("PRECIO_INPUT_USD_MTOK", "PRECIO_OUTPUT_USD_MTOK"):
        monkeypatch.delenv(k, raising=False)
    salida = tmp_path / "res"
    await main(["--modo", "despiece", "--llm", "fake", "--limite", "2", "--salida", str(salida)])
    archivos = list(salida.glob("*_despiece.json"))
    assert len(archivos) == 1
    d = json.loads(archivos[0].read_text(encoding="utf-8"))
    assert d["modo"] == "despiece" and d["llm"] == "fake"
    r = d["despiece"]
    for clave in ("exactitud_piezas", "exactitud_cantos", "placas_vs_cota", "casos", "errores_tools"):
        assert clave in r
    assert len(r["casos"]) == 2 and r["exactitud_piezas"] == 1.0
    assert r["sobrantes_total"] == 0 and r["casos_con_sobrantes"] == []
    assert r["placas_vs_cota"]["placas"] >= r["placas_vs_cota"]["cota"] >= 1
    assert d["costo_estimado_usd"] is None
    resumen = (salida / "resumen.md").read_text(encoding="utf-8")
    assert "fake" in resumen and "Exactitud de piezas" in resumen


async def test_run_eval_conversacion_fake(tmp_path, monkeypatch):
    monkeypatch.setenv("TRACES_DIR", str(tmp_path / "trazas"))
    monkeypatch.setenv("PRECIO_INPUT_USD_MTOK", "1")
    monkeypatch.setenv("PRECIO_OUTPUT_USD_MTOK", "5")
    salida = tmp_path / "res"
    await main(["--modo", "conversacion", "--llm", "fake", "--limite", "3", "--salida", str(salida)])
    d = json.loads(next(salida.glob("*_conversacion.json")).read_text(encoding="utf-8"))
    c = d["conversacion"]
    for clave in ("task_success", "turnos_promedio", "latencia_ms", "tokens", "errores_tools", "conversaciones"):
        assert clave in c
    assert c["task_success"] == 1.0 and len(c["conversaciones"]) == 3
    assert c["latencia_ms"]["p50"] is not None and c["latencia_ms"]["p95"] is not None
    assert d["costo_estimado_usd"] == 0  # el fake no consume tokens


async def test_run_eval_real_sin_api_key_falla_rapido(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(SystemExit) as e:
        await main(["--modo", "conversacion", "--llm", "real", "--salida", str(tmp_path)])
    assert "ANTHROPIC_API_KEY" in str(e.value)


def test_datasets_cumplen_el_minimo():
    base = Path("evals/dataset")
    casos = json.loads((base / "casos_despiece.json").read_text(encoding="utf-8"))["casos"]
    assert len(casos) >= 15
    ids = [c["id"] for c in casos]
    assert len(set(ids)) == len(ids) and all(c["esperado"] for c in casos)
    assert sum(1 for c in casos if not c["derivado_del_motor"]) >= 6
    assert all(c["estado"] == "pendiente_confirmacion" and c["fuente"]
               for c in casos if c["id"].startswith("G"))
    convs = json.loads((base / "conversaciones.json").read_text(encoding="utf-8"))["conversaciones"]
    assert len(convs) >= 8
    assert all(c["fake_script"] and c["esperado"]["estado_final"] for c in convs)


async def test_run_eval_separa_golden_de_regresion(tmp_path, monkeypatch):
    monkeypatch.setenv("TRACES_DIR", str(tmp_path / "trazas"))
    salida = tmp_path / "res"
    await main(["--modo", "despiece", "--llm", "fake", "--salida", str(salida)])
    d = json.loads(next(salida.glob("*_despiece.json")).read_text(encoding="utf-8"))["despiece"]
    g, r = d["golden"], d["regresion"]
    assert g["n_casos"] == 6 and r["n_casos"] == 11 and d["n_casos"] == 17
    assert d["exactitud_piezas"] == g["exactitud_piezas"]  # el titular es la cifra golden
    assert g["placas_vs_cota"]["placas"] + r["placas_vs_cota"]["placas"] == d["placas_vs_cota"]["placas"]
    resumen = (salida / "resumen.md").read_text(encoding="utf-8")
    assert "Casos golden (calculados a mano" in resumen
    assert "regresión (derivados del motor)" in resumen
    assert "| G01_cocina_bajo_800_puertas | golden |" in resumen
    assert "| S01_bajo_300_una_puerta | regresión |" in resumen


async def test_modo_real_usa_usuario_simulado_cuando_el_agente_pregunta(tmp_path):
    """El agente real pregunta antes de calcular: el usuario simulado contesta y el guion aprueba."""
    from src.agents.acciones import AccionAgente
    from src.agents.llm import FakeLLM
    from src.catalogo.repositorio import CatalogoLocal
    from src.observabilidad.trazas import Trazador
    from src.tools.catalogo_mcp import CatalogoLocalAsync
    from src.tools.registro import crear_registro
    from evals.run_eval import RespuestaSimulada, _correr_conversacion

    base = Path(__file__).resolve().parents[2] / "evals" / "dataset"
    conv = json.loads((base / "conversaciones.json").read_text(encoding="utf-8"))["conversaciones"][0]
    script = [AccionAgente(**a) for a in conv["fake_script"]]
    agente = FakeLLM([AccionAgente(accion="preguntar", mensaje="¿Qué color querés?"), *script])
    simulador = FakeLLM([RespuestaSimulada(mensaje="Blanco, el que vos sugieras.")])
    registro = crear_registro(CatalogoLocalAsync(CatalogoLocal(Path("data/catalogo"))))

    r = await _correr_conversacion(conv, "real", registro, Trazador(tmp_path / "tr"), tmp_path,
                                   llm=agente, simulador=simulador)

    assert r["error"] is None and r["estado_final"] == "finalizado" and r["exito"]
    assert len(simulador.llamadas) == 1
    roles = [t["rol"] for t in r["transcripcion"]]
    assert roles[:4] == ["usuario", "asistente", "usuario", "asistente"]
    assert r["transcripcion"][2]["texto"] == "Blanco, el que vos sugieras."


async def test_modo_real_corta_si_nunca_llega_a_revision(tmp_path):
    from src.agents.acciones import AccionAgente
    from src.agents.llm import FakeLLM
    from src.catalogo.repositorio import CatalogoLocal
    from src.observabilidad.trazas import Trazador
    from src.tools.catalogo_mcp import CatalogoLocalAsync
    from src.tools.registro import crear_registro
    from evals.run_eval import MAX_RESPUESTAS_SIMULADAS, RespuestaSimulada, _correr_conversacion

    conv = {"id": "X", "descripcion": "algo", "turnos": [{"usuario": "hola"}, {"decision": "aprobar"}],
            "esperado": {"estado_final": "finalizado"}}
    n = MAX_RESPUESTAS_SIMULADAS + 1
    agente = FakeLLM([AccionAgente(accion="preguntar", mensaje="¿y?") for _ in range(n)])
    simulador = FakeLLM([RespuestaSimulada(mensaje="no sé") for _ in range(n)])
    registro = crear_registro(CatalogoLocalAsync(CatalogoLocal(Path("data/catalogo"))))

    r = await _correr_conversacion(conv, "real", registro, Trazador(tmp_path / "tr"), tmp_path,
                                   llm=agente, simulador=simulador)

    assert r["error"] == "sin_revision_tras_max_respuestas" and not r["exito"]
    assert len(simulador.llamadas) == MAX_RESPUESTAS_SIMULADAS


async def test_modo_real_sin_decisiones_no_simula_al_usuario(tmp_path):
    """Una consulta (sin aprobar ni rechazar) termina tras los turnos del guion: el usuario
    simulado no debe empujar a calcular un despiece que el caso no pide."""
    from src.agents.acciones import AccionAgente
    from src.agents.llm import FakeLLM
    from src.catalogo.repositorio import CatalogoLocal
    from src.observabilidad.trazas import Trazador
    from src.tools.catalogo_mcp import CatalogoLocalAsync
    from src.tools.registro import crear_registro
    from evals.run_eval import _correr_conversacion

    conv = {"id": "Q", "descripcion": "consulta", "turnos": [{"usuario": "¿Qué blancos hay?"}],
            "esperado": {"estado_final": "conversando"}}
    agente = FakeLLM([AccionAgente(accion="preguntar", mensaje="Hay Blanco Tundra.")])
    simulador = FakeLLM([])
    registro = crear_registro(CatalogoLocalAsync(CatalogoLocal(Path("data/catalogo"))))
    r = await _correr_conversacion(conv, "real", registro, Trazador(tmp_path / "tr"), tmp_path,
                                   llm=agente, simulador=simulador)
    assert r["exito"] and r["estado_final"] == "conversando" and simulador.llamadas == []
    assert "espec_obtenida" in r


async def test_se_compara_la_espec_completada_por_las_tools(tmp_path):
    """El LLM puede dejar '80 cm' y módulos sin ancho: vale la espec que usaron las tools."""
    from src.agents.acciones import AccionAgente
    from src.agents.llm import FakeLLM
    from src.catalogo.repositorio import CatalogoLocal
    from src.observabilidad.trazas import Trazador
    from src.tools.catalogo_mcp import CatalogoLocalAsync
    from src.tools.registro import crear_registro
    from evals.run_eval import _correr_conversacion

    borrador = {"tipo": "bajo_mesada", "ancho_total": "80 cm", "alto_total": "90 cm",
                "profundidad": "60 cm", "material_cuerpo": "180TXTMDF18",
                "material_frentes": "180TXTMDF18",
                "modulos": [{"frente": "puertas", "n_puertas": 2}]}
    agente = FakeLLM([AccionAgente(accion="usar_tool", tool="seleccionar_mueble", args={"tipo": "bajo_mesada"}),
                      AccionAgente(accion="usar_tool", tool="calcular_despiece", args={"espec": borrador}),
                      AccionAgente(accion="proponer_revision", mensaje="¿Va?")])
    conv = {"id": "E", "turnos": [{"usuario": "bajo de 80"}, {"decision": "aprobar"}],
            "esperado": {"estado_final": "finalizado",
                         "espec": {"ancho_total": 800, "modulos": [{"ancho": 800, "n_puertas": 2}]}}}
    registro = crear_registro(CatalogoLocalAsync(CatalogoLocal(Path("data/catalogo"))))
    r = await _correr_conversacion(conv, "real", registro, Trazador(tmp_path / "tr"), tmp_path,
                                   llm=agente, simulador=FakeLLM([]))
    assert r["exito"], r
