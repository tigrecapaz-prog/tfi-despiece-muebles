import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command

from src.agents.acciones import AccionAgente
from src.agents.grafo import MAX_PASOS, construir_grafo
from src.agents.llm import FakeLLM, LLMError
from src.catalogo.repositorio import CatalogoLocal
from src.observabilidad.trazas import Trazador
from src.tools.catalogo_mcp import CatalogoLocalAsync
from src.tools.exportar import CABECERA_PLANILLA
from src.tools.registro import crear_registro

NO_PUDE = "No pude completar este paso; ¿me lo repetís con más detalle?"


@pytest.fixture(scope="module")
def reg():
    return crear_registro(CatalogoLocalAsync(CatalogoLocal(Path("data/catalogo"))))


def espec_bajo(**kw):
    base = dict(tipo="bajo_mesada", ancho_total=800, alto_total=900, profundidad=600,
                material_cuerpo="180TXTMDF18", material_frentes="180TXTMDF18",
                modulos=[dict(ancho=800, frente="puertas", n_puertas=2, estante=True,
                              bisagra="BIS-35-SUP")])
    base.update(kw)
    return base


def entrada(texto):
    return {"mensajes": [{"rol": "usuario", "contenido": texto}]}


def cfg(thread="p1"):
    return {"configurable": {"thread_id": thread}}


def tool(nombre, **args):
    return AccionAgente(accion="usar_tool", tool=nombre, args=args)


def preguntar(msg):
    return AccionAgente(accion="preguntar", mensaje=msg)


def guion_hasta_revision():
    return [tool("seleccionar_mueble", tipo="bajo_mesada"),
            tool("calcular_despiece", espec=espec_bajo()),
            AccionAgente(accion="proponer_revision", mensaje="¿Te parece bien así?")]


async def test_turno_que_pregunta(reg):
    llm = FakeLLM([preguntar("¿Qué mueble querés armar?")])
    g = construir_grafo(llm, reg, InMemorySaver())
    r = await g.ainvoke(entrada("Hola"), cfg())
    assert r["estado"] == "conversando"
    assert r["mensajes"][-1] == {"rol": "asistente", "contenido": "¿Qué mueble querés armar?"}
    assert r["pasos"] == 1
    # Antes de elegir tipo sólo se ofrecen las tools de exploración.
    instr = llm.llamadas[0]["instrucciones"]
    assert "seleccionar_mueble" in instr and "calcular_despiece" not in instr
    assert llm.llamadas[0]["schema"] is AccionAgente


async def test_revision_aprobar_finaliza(reg):
    llm = FakeLLM(guion_hasta_revision())
    g = construir_grafo(llm, reg, InMemorySaver())
    r = await g.ainvoke(entrada("Quiero un bajo mesada de 80 cm"), cfg())
    assert "__interrupt__" in r
    resumen = r["__interrupt__"][0].value["resumen"]
    assert any(p["designacion"] == "puerta" for p in resumen["piezas"])
    assert resumen["herrajes"] and "advertencias" in resumen
    estado = await g.aget_state(cfg())
    assert estado.values["estado"] == "esperando_aprobacion" and estado.next == ("revision",)
    assert estado.values["tipo"] == "bajo_mesada" and estado.values["espec"] == espec_bajo()
    # Con tipo elegido se ofrecen las tools de la skill.
    assert "calcular_despiece" in llm.llamadas[1]["instrucciones"]

    r = await g.ainvoke(Command(resume={"decision": "aprobar", "comentario": ""}), cfg())
    assert r["estado"] == "finalizado"
    assert r["planilla_csv"].startswith(CABECERA_PLANILLA)
    assert r["resultado_corte"]["placas"]
    assert r["mensajes"][-1]["rol"] == "asistente"


async def test_revision_modificar_vuelve_al_agente(reg):
    llm = FakeLLM(guion_hasta_revision() + [preguntar("¿De qué alto querés los cajones?")])
    g = construir_grafo(llm, reg, InMemorySaver())
    await g.ainvoke(entrada("Quiero un bajo mesada"), cfg())
    antes = (await g.aget_state(cfg())).values["espec"]
    r = await g.ainvoke(Command(resume={"decision": "modificar", "comentario": "mejor 3 cajones"}),
                        cfg())
    assert r["espec"] == antes
    assert {"rol": "usuario", "contenido": "mejor 3 cajones"} in r["mensajes"]
    assert r["estado"] == "conversando"
    assert r["mensajes"][-1]["contenido"] == "¿De qué alto querés los cajones?"
    assert "__interrupt__" not in r


async def test_revision_decision_invalida_se_trata_como_modificar(reg):
    llm = FakeLLM(guion_hasta_revision() + [preguntar("Dale, ¿qué cambiamos?")])
    g = construir_grafo(llm, reg, InMemorySaver())
    await g.ainvoke(entrada("Quiero un bajo mesada"), cfg())
    r = await g.ainvoke(Command(resume="cambiá el color"), cfg())
    assert {"rol": "usuario", "contenido": "cambiá el color"} in r["mensajes"]
    assert r["estado"] == "conversando"


async def test_revision_rechazar_descarta(reg):
    g = construir_grafo(FakeLLM(guion_hasta_revision()), reg, InMemorySaver())
    await g.ainvoke(entrada("Quiero un bajo mesada"), cfg())
    r = await g.ainvoke(Command(resume={"decision": "rechazar", "comentario": ""}), cfg())
    assert r["estado"] == "descartado"
    assert r.get("planilla_csv") is None


async def test_tool_inexistente_es_error_y_el_turno_sigue(reg):
    llm = FakeLLM([tool("borrar_todo"), preguntar("No pude hacer eso. ¿Qué mueble querés?")])
    g = construir_grafo(llm, reg, InMemorySaver())
    r = await g.ainvoke(entrada("borrá todo"), cfg())
    msg_tool = [m for m in r["mensajes"] if m["rol"] == "tool"]
    assert len(msg_tool) == 1 and msg_tool[0]["ok"] is False
    assert msg_tool[0]["tool"] == "borrar_todo" and "borrar_todo" in msg_tool[0]["contenido"]
    assert r["mensajes"][-1]["rol"] == "asistente" and r["estado"] == "conversando"
    # El segundo paso del LLM ve el error de la tool en el payload.
    assert any(m.get("rol") == "tool" for m in llm.llamadas[1]["payload"]["mensajes"])


async def test_proponer_revision_sin_despiece_es_error(reg):
    llm = FakeLLM([AccionAgente(accion="proponer_revision"), preguntar("¿Qué medidas tiene?")])
    g = construir_grafo(llm, reg, InMemorySaver())
    r = await g.ainvoke(entrada("listo"), cfg())
    assert "__interrupt__" not in r and r["estado"] == "conversando"
    assert any(m["rol"] == "tool" and m["ok"] is False for m in r["mensajes"])


async def test_supera_max_pasos(reg, tmp_path):
    llm = FakeLLM([tool("buscar_catalogo", tipo="placas") for _ in range(MAX_PASOS + 1)])
    t = Trazador(tmp_path)
    g = construir_grafo(llm, reg, InMemorySaver(), t)
    r = await g.ainvoke(entrada("mostrame placas"), cfg())
    assert MAX_PASOS == 8 and len(llm.llamadas) == MAX_PASOS
    assert r["mensajes"][-1] == {"rol": "asistente", "contenido": NO_PUDE}
    assert r["estado"] == "conversando"
    turnos = [e for f in tmp_path.glob("*.jsonl") for e in map(json.loads, f.read_text(
        encoding="utf-8").splitlines()) if e["evento"] == "turno"]
    assert [e["agoto_pasos"] for e in turnos] == [True]


async def test_turno_normal_no_agota_pasos(reg, tmp_path):
    t = Trazador(tmp_path)
    g = construir_grafo(FakeLLM([preguntar("¿qué mueble?")]), reg, InMemorySaver(), t)
    await g.ainvoke(entrada("hola"), cfg())
    turno = next(e for f in tmp_path.glob("*.jsonl") for e in map(json.loads, f.read_text(
        encoding="utf-8").splitlines()) if e["evento"] == "turno")
    assert turno["agoto_pasos"] is False


async def test_llm_error_no_rompe(reg):
    g = construir_grafo(FakeLLM([LLMError("x")]), reg, InMemorySaver())
    r = await g.ainvoke(entrada("hola"), cfg())
    assert r["mensajes"][-1] == {"rol": "asistente", "contenido": NO_PUDE}


async def test_pasos_se_reinician_por_turno(reg):
    llm = FakeLLM([tool("buscar_catalogo", tipo="placas"), preguntar("a"), preguntar("b")])
    g = construir_grafo(llm, reg, InMemorySaver())
    r = await g.ainvoke(entrada("uno"), cfg())
    assert r["pasos"] == 2
    r = await g.ainvoke(entrada("dos"), cfg())
    assert r["pasos"] == 1 and len(r["mensajes"]) == 5  # memoria del hilo


async def test_finalizar_con_pieza_que_no_entra(reg):
    g = construir_grafo(FakeLLM(guion_hasta_revision()), reg, InMemorySaver())
    await g.ainvoke(entrada("bajo mesada"), cfg())
    # Forzamos un despiece imposible de cortar (pieza más grande que la placa).
    gigante = dict(designacion="gigante", cantidad=1, largo_final=5000, ancho_final=500,
                   espesor=18, material="180TXTMDF18")
    await g.aupdate_state(cfg(), {"despiece": {"piezas": [gigante], "herrajes": [],
                                                "advertencias": []}})
    r = await g.ainvoke(Command(resume={"decision": "aprobar", "comentario": ""}), cfg())
    assert r["estado"] == "conversando"
    assert r["mensajes"][-1]["rol"] == "asistente" and "gigante" in r["mensajes"][-1]["contenido"]
    assert r.get("planilla_csv") is None


async def test_trazas_de_tool_y_turno(reg, tmp_path):
    tr = Trazador(tmp_path)
    llm = FakeLLM([tool("seleccionar_mueble", tipo="placard"), preguntar("¿Medidas del hueco?")])
    g = construir_grafo(llm, reg, InMemorySaver(), trazador=tr)
    await g.ainvoke(entrada("un placard"), cfg())
    eventos = tr.leer(datetime.now(timezone.utc).date())
    t = [e for e in eventos if e["evento"] == "tool"]
    assert t and t[0]["tool"] == "seleccionar_mueble" and t[0]["ok"] is True and "ms" in t[0]
    assert any(e["evento"] == "turno" for e in eventos)


async def test_persistencia_sqlite_retoma_en_grafo_nuevo(reg, tmp_path):
    db = str(tmp_path / "checkpoints.sqlite")
    async with AsyncSqliteSaver.from_conn_string(db) as saver:
        g = construir_grafo(FakeLLM(guion_hasta_revision()), reg, saver)
        r = await g.ainvoke(entrada("Quiero un bajo mesada"), cfg("proy-42"))
        assert "__interrupt__" in r
    async with AsyncSqliteSaver.from_conn_string(db) as saver2:
        g2 = construir_grafo(FakeLLM([]), reg, saver2)
        previo = await g2.aget_state(cfg("proy-42"))
        assert previo.next == ("revision",)
        r = await g2.ainvoke(Command(resume={"decision": "aprobar", "comentario": ""}),
                             cfg("proy-42"))
        assert r["estado"] == "finalizado"
        assert r["planilla_csv"].startswith(CABECERA_PLANILLA)


async def test_llm_no_puede_usar_tools_finales(reg):
    llm = FakeLLM([tool("optimizar_corte", piezas=[]), preguntar("No puedo hacer eso todavía.")])
    g = construir_grafo(llm, reg, InMemorySaver())
    r = await g.ainvoke(entrada("optimizá el corte"), cfg())
    msgs = [m for m in r["mensajes"] if m["rol"] == "tool"]
    assert len(msgs) == 1 and msgs[0]["tool"] == "optimizar_corte" and msgs[0]["ok"] is False


def test_tools_permitidas_excluye_finales_aunque_la_skill_las_liste(monkeypatch):
    from types import SimpleNamespace
    from src.agents import grafo
    monkeypatch.setattr(grafo, "load_skill", lambda t: SimpleNamespace(
        allowed_tools=["calcular_despiece", "optimizar_corte", "exportar_planilla"]))
    assert grafo.tools_permitidas("bajo_mesada") == ["calcular_despiece", "seleccionar_mueble"]


async def test_placa_faltante_o_pieza_gigante_frenan_antes_de_la_revision(reg):
    for espec in (espec_bajo(material_frentes="NO-EXISTE"), espec_bajo(alto_total=3000)):
        llm = FakeLLM([tool("seleccionar_mueble", tipo="bajo_mesada"),
                       tool("validar_diseno", espec=espec),
                       tool("calcular_despiece", espec=espec),
                       AccionAgente(accion="proponer_revision"),
                       preguntar("Hay que cambiar algo del diseño.")])
        g = construir_grafo(llm, reg, InMemorySaver())
        r = await g.ainvoke(entrada("bajo mesada"), cfg())
        assert "__interrupt__" not in r and r["estado"] == "conversando"
        validacion = [m for m in r["mensajes"] if m.get("tool") == "validar_diseno"][0]
        assert any(p["severidad"] == "error" for p in validacion["contenido"])
        assert r["despiece"] is None


# --------------------------------------------------------------- F: revisión, colores, payload, salidas
async def test_resumen_de_revision_trae_cantos_y_nombres_de_placa(reg):
    g = construir_grafo(FakeLLM(guion_hasta_revision()), reg, InMemorySaver())
    r = await g.ainvoke(entrada("bajo mesada"), cfg())
    resumen = r["__interrupt__"][0].value["resumen"]
    puerta = [p for p in resumen["piezas"] if p["designacion"] == "puerta"][0]
    assert puerta["cantos"] == "L1 L2 A1 A2"
    assert puerta["material"] == "Almendra (180TXTMDF18)"
    travesano = [p for p in resumen["piezas"] if p["designacion"] == "travesaño superior"][0]
    assert travesano["cantos"] == "sin canto"
    assert "Almendra (180TXTMDF18)" in resumen["placas"]


async def test_con_skill_de_mueble_se_agrega_la_de_colores(reg):
    llm = FakeLLM([tool("seleccionar_mueble", tipo="vanitory"), preguntar("¿Qué medidas?")])
    g = construir_grafo(llm, reg, InMemorySaver())
    await g.ainvoke(entrada("un vanitory"), cfg())
    assert "SKILL: combinacion-colores" not in llm.llamadas[0]["instrucciones"]
    instr = llm.llamadas[1]["instrucciones"]
    assert "SKILL: vanitory" in instr and "SKILL: combinacion-colores" in instr


async def test_payload_al_llm_lleva_un_resumen_compacto_del_despiece(reg):
    llm = FakeLLM(guion_hasta_revision())
    g = construir_grafo(llm, reg, InMemorySaver())
    await g.ainvoke(entrada("bajo mesada"), cfg())
    compacto = llm.llamadas[2]["payload"]["despiece"]
    assert "piezas" not in compacto
    assert compacto["n_piezas"] > 0 and compacto["materiales"] == ["180TXTMDF18", "FONDO-MDF-55-BL"]
    assert compacto["advertencias"] == []
    assert llm.llamadas[0]["payload"]["despiece"] is None


async def test_finalizar_guarda_herrajes_y_planos(reg):
    from src.tools.exportar import CABECERA_HERRAJES
    g = construir_grafo(FakeLLM(guion_hasta_revision()), reg, InMemorySaver())
    await g.ainvoke(entrada("bajo mesada"), cfg())
    r = await g.ainvoke(Command(resume={"decision": "aprobar", "comentario": ""}), cfg())
    assert r["herrajes_csv"].startswith(CABECERA_HERRAJES) and "BIS-35-SUP" in r["herrajes_csv"]
    assert len(r["planos_svg"]) == len(r["resultado_corte"]["placas"])
    assert all(s.startswith("<svg") for s in r["planos_svg"])
