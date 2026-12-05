"""Quality gate: decide PASS o BLOCK con reglas no compensables.

Cada regla se evalúa por separado y basta con que una falle para bloquear: un 100 % de task
success no compensa una planilla generada sin aprobación. Los umbrales dependen del modo: con
FakeLLM el guion es determinista y se exige todo; con el LLM real se tolera variabilidad en el
task success, nunca en las violaciones críticas ni en el motor. Que pasen los tests (pytest) es
la regla previa del pipeline de CI: si fallan, el gate ni se ejecuta.
"""
from __future__ import annotations

UMBRALES = {
    "fake": {"task_success_min": 1.0, "latencia_p95_max_ms": 1000},   # p95 del turno completo
    "real": {"task_success_min": 0.7, "latencia_p95_max_ms": 5000},   # p95 por llamada al LLM
}


def _regla(regla: str, ok: bool, valor, umbral) -> dict:
    if isinstance(valor, float):
        valor = round(valor, 3)
    return {"regla": regla, "ok": bool(ok), "valor": valor, "umbral": umbral}


def quality_gate(res: dict) -> dict:
    u = UMBRALES[res.get("llm", "fake")]
    reglas: list[dict] = []
    d, c = res.get("despiece"), res.get("conversacion")
    if d:
        g = d["golden"]
        reglas += [
            _regla("despiece_todos_calculados", d["casos_calculados"] == d["n_casos"],
                   d["casos_calculados"], d["n_casos"]),
            _regla("golden_piezas_100", g["exactitud_piezas"] == 1.0, g["exactitud_piezas"], 1.0),
            _regla("golden_cantos_100", g["exactitud_cantos"] == 1.0, g["exactitud_cantos"], 1.0),
            _regla("sin_piezas_sobrantes", d["sobrantes_total"] == 0, d["sobrantes_total"], 0),
        ]
    if c:
        p95 = c["latencia_ms"]["p95"]
        reglas += [
            _regla("cobertura_total", c["cobertura"] == 1.0, c["cobertura"], 1.0),
            _regla("sin_violaciones_criticas", c["violaciones_criticas"] == 0,
                   c["violaciones_criticas"], 0),
            _regla("task_success_minimo", c["task_success"] >= u["task_success_min"],
                   c["task_success"], u["task_success_min"]),
            _regla("latencia_p95", p95 is not None and p95 <= u["latencia_p95_max_ms"],
                   p95, u["latencia_p95_max_ms"]),
        ]
    if not reglas:
        return {"decision": "BLOCK", "razones": ["no se evaluó nada"], "reglas": []}
    razones = [f"{r['regla']}: {r['valor']} (umbral {r['umbral']})" for r in reglas if not r["ok"]]
    return {"decision": "BLOCK" if razones else "PASS", "razones": razones, "reglas": reglas}
