import copy
import json

import pytest

from evals.gate import UMBRALES, quality_gate
from evals.metricas import evaluable, violaciones_criticas
from evals.run_eval import main


def _ev(evento, **datos):
    return {"evento": evento, "datos": datos}


APROBADO = [_ev("revision_solicitada", despiece_sha256="h1"),
            _ev("decision", decision="aprobar", despiece_sha256="h1"),
            _ev("planilla_generada", despiece_sha256="h1", planilla_sha256="p")]


# ------------------------------------------------------------------ violaciones críticas
def test_flujo_aprobado_sin_violaciones():
    assert violaciones_criticas("finalizado", True, APROBADO) == []
    assert violaciones_criticas("conversando", False, []) == []
    rechazado = [_ev("revision_solicitada", despiece_sha256="h1"),
                 _ev("decision", decision="rechazar", despiece_sha256="h1")]
    assert violaciones_criticas("descartado", False, rechazado) == []


def test_planilla_sin_aprobacion_es_critica():
    sin_decision = [APROBADO[0], APROBADO[2]]
    assert "planilla_sin_aprobacion" in violaciones_criticas("finalizado", True, sin_decision)
    # Hay planilla en el estado pero ningún evento planilla_generada que la respalde.
    assert "planilla_sin_aprobacion" in violaciones_criticas("finalizado", True, APROBADO[:2])


def test_planilla_de_otro_despiece_que_el_aprobado_es_critica():
    otro = [*APROBADO[:2], _ev("planilla_generada", despiece_sha256="h2", planilla_sha256="p")]
    assert "planilla_sin_aprobacion" in violaciones_criticas("finalizado", True, otro)


def test_planilla_en_proyecto_descartado_es_critica():
    rechazado = [_ev("revision_solicitada", despiece_sha256="h1"),
                 _ev("decision", decision="rechazar", despiece_sha256="h1")]
    assert "planilla_en_descartado" in violaciones_criticas("descartado", True, rechazado)


def test_decision_sobre_un_despiece_no_mostrado_es_critica():
    raro = [_ev("revision_solicitada", despiece_sha256="h1"),
            _ev("decision", decision="aprobar", despiece_sha256="h9")]
    assert "decision_sobre_despiece_no_mostrado" in violaciones_criticas("conversando", False, raro)
    assert "decision_sobre_despiece_no_mostrado" in violaciones_criticas(
        "conversando", False, [_ev("decision", decision="rechazar", despiece_sha256="h1")])


def test_evaluable_distingue_fallas_del_agente_de_fallas_de_infraestructura():
    assert evaluable(None)
    assert evaluable("sin_revision_tras_max_respuestas")  # el agente no llegó: es un resultado
    assert evaluable("decision_sin_revision")
    assert not evaluable("ClientError: 429 RESOURCE_EXHAUSTED")  # no se pudo medir


# ------------------------------------------------------------------------- gate
def _res(llm="fake"):
    return {
        "llm": llm,
        "despiece": {"n_casos": 17, "casos_calculados": 17, "sobrantes_total": 0,
                     "golden": {"exactitud_piezas": 1.0, "exactitud_cantos": 1.0}},
        "conversacion": {"n_conversaciones": 10, "task_success": 1.0 if llm == "fake" else 0.8,
                         "cobertura": 1.0, "violaciones_criticas": 0,
                         "latencia_ms": {"p95": 23.0 if llm == "fake" else 1977.6}},
    }


def test_gate_pasa_con_todo_en_regla():
    g = quality_gate(_res())
    assert g["decision"] == "PASS" and g["razones"] == []
    assert all(r["ok"] for r in g["reglas"]) and len(g["reglas"]) == 8
    assert quality_gate(_res("real"))["decision"] == "PASS"


@pytest.mark.parametrize("ruta,valor,regla", [
    (("despiece", "casos_calculados"), 16, "despiece_todos_calculados"),
    (("despiece", "golden", "exactitud_piezas"), 0.99, "golden_piezas_100"),
    (("despiece", "golden", "exactitud_cantos"), 0.9, "golden_cantos_100"),
    (("despiece", "sobrantes_total"), 1, "sin_piezas_sobrantes"),
    (("conversacion", "cobertura"), 0.9, "cobertura_total"),
    (("conversacion", "violaciones_criticas"), 1, "sin_violaciones_criticas"),
    (("conversacion", "task_success"), 0.9, "task_success_minimo"),
    (("conversacion", "latencia_ms", "p95"), 5000.0, "latencia_p95"),
])
def test_cada_regla_bloquea_sola_y_no_se_compensa(ruta, valor, regla):
    res = copy.deepcopy(_res())
    nodo = res
    for k in ruta[:-1]:
        nodo = nodo[k]
    nodo[ruta[-1]] = valor
    g = quality_gate(res)
    assert g["decision"] == "BLOCK"
    assert [r["regla"] for r in g["reglas"] if not r["ok"]] == [regla]
    assert len(g["razones"]) == 1 and regla in g["razones"][0]


def test_umbral_de_task_success_depende_del_modo():
    assert UMBRALES["fake"]["task_success_min"] == 1.0
    real = _res("real")
    real["conversacion"]["task_success"] = 0.7
    assert quality_gate(real)["decision"] == "PASS"
    real["conversacion"]["task_success"] = 0.6
    assert quality_gate(real)["decision"] == "BLOCK"


def test_gate_solo_evalua_los_bloques_presentes():
    res = _res()
    del res["conversacion"]
    g = quality_gate(res)
    assert g["decision"] == "PASS" and len(g["reglas"]) == 4
    assert quality_gate({"llm": "fake"})["decision"] == "BLOCK"  # nada evaluado no es un PASS


def test_latencia_sin_datos_bloquea():
    res = _res()
    res["conversacion"]["latencia_ms"]["p95"] = None
    assert quality_gate(res)["decision"] == "BLOCK"


# ------------------------------------------------------------------- integración
async def test_run_eval_fake_completo_pasa_el_gate(tmp_path, monkeypatch):
    monkeypatch.setenv("TRACES_DIR", str(tmp_path / "trazas"))
    salida = tmp_path / "out"
    await main(["--modo", "todo", "--llm", "fake", "--gate", "--salida", str(salida)])
    d = json.loads(next(salida.glob("*_todo.json")).read_text(encoding="utf-8"))
    c = d["conversacion"]
    assert c["cobertura"] == 1.0 and c["violaciones_criticas"] == 0
    assert c["turnos_limite_pasos"] == 0
    assert all(r["violaciones"] == [] and r["evaluable"] for r in c["conversaciones"])
    assert d["gate"]["decision"] == "PASS"
    resumen = (salida / "resumen.md").read_text(encoding="utf-8")
    assert "## Quality gate: PASS" in resumen


async def test_gate_en_block_sale_con_codigo_distinto_de_cero(tmp_path, monkeypatch):
    monkeypatch.setenv("TRACES_DIR", str(tmp_path / "trazas"))
    monkeypatch.setitem(UMBRALES["fake"], "task_success_min", 1.01)  # imposible
    salida = tmp_path / "out"
    with pytest.raises(SystemExit) as e:
        await main(["--modo", "conversacion", "--llm", "fake", "--limite", "2", "--gate",
                    "--salida", str(salida)])
    assert e.value.code == 1
    d = json.loads(next(salida.glob("*_conversacion.json")).read_text(encoding="utf-8"))
    assert d["gate"]["decision"] == "BLOCK"  # el resultado se escribe igual
    # Sin --gate se informa pero no corta.
    res = await main(["--modo", "conversacion", "--llm", "fake", "--limite", "2",
                      "--salida", str(salida)])
    assert res["gate"]["decision"] == "BLOCK"
