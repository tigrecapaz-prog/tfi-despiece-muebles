"""Runner de evaluacion: python -m evals.run_eval --modo {despiece,conversacion,todo} --llm {fake,real}.

Escribe <salida>/<fecha>_<modo>.json y <salida>/resumen.md. Las trazas de la corrida van a
TRACES_DIR/evals (un run_id por caso o conversacion) y de ahi salen latencia, tokens y errores.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import tempfile
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver
from pydantic import BaseModel

from evals.gate import quality_gate
from evals.metricas import (comparar_piezas, espec_contiene, evaluable, percentil,
                            violaciones_criticas)
from src.agents.acciones import AccionAgente
from src.agents.grafo import construir_grafo
from src.agents.llm import LLM, FakeLLM, crear_llm_desde_env, decidir_con_reintento
from src.agents.servicio import ServicioDiseno
from src.catalogo.repositorio import CatalogoLocal
from src.despiece.modelos import Pieza
from src.memory.proyectos import ProyectosRepo
from src.observabilidad.langfuse_obs import obs
from src.observabilidad.trazas import Trazador, usar_run_id
from src.tools.catalogo_mcp import CatalogoLocalAsync
from src.tools.registro import crear_registro

DATASET = Path(__file__).resolve().parent / "dataset"
SALIDA = Path(__file__).resolve().parent / "resultados"
CATALOGO = Path("data/catalogo")
CLAVES_API = {"gemini": "GEMINI_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}


# ------------------------------------------------------------------------------ trazas
def _eventos(trazador: Trazador, run_ids: set[str], desde: date) -> list[dict]:
    hoy = datetime.now(timezone.utc).date()
    dias = [desde + timedelta(days=i) for i in range((hoy - desde).days + 1)]
    return [e for d in dias for e in trazador.leer(d) if e.get("run_id") in run_ids]


def _metricas_trazas(eventos: list[dict]) -> dict:
    llm = [e for e in eventos if e["evento"] == "llm_called"]
    lat_llm = [e["latency_ms"] for e in llm if e.get("latency_ms") is not None]
    lat_turno = [e["ms"] for e in eventos if e["evento"] == "turno" and e.get("ms") is not None]
    tools = [e for e in eventos if e["evento"] == "tool"]
    fallidas = [e for e in tools if not e.get("ok")]
    por_tool: dict[str, int] = {}
    for e in fallidas:
        por_tool[e["tool"]] = por_tool.get(e["tool"], 0) + 1
    usar_llm = bool(lat_llm)
    lat = lat_llm if usar_llm else lat_turno
    return {
        "latencia_ms": {"fuente": "llm_called" if usar_llm else "turno (bucle del agente)",
                        "p50": percentil(lat, 50), "p95": percentil(lat, 95), "n": len(lat)},
        "latencia_turno_ms": {"p50": percentil(lat_turno, 50), "p95": percentil(lat_turno, 95),
                              "n": len(lat_turno)},
        "tokens": {"input": sum(e.get("input_tokens") or 0 for e in llm),
                   "output": sum(e.get("output_tokens") or 0 for e in llm), "llamadas": len(llm)},
        "errores_tools": {"llamadas": len(tools), "fallidas": len(fallidas), "por_tool": por_tool,
                          "tasa": len(fallidas) / len(tools) if tools else 0.0},
        "errores_llm": sum(1 for e in eventos if e["evento"] in ("llm_error", "llm_fallo")),
        "llm_timeouts": sum(1 for e in eventos if e["evento"] == "llm_timeout"),
        "turnos_limite_pasos": sum(1 for e in eventos
                                   if e["evento"] == "turno" and e.get("agoto_pasos")),
    }


def costo_estimado(tokens: dict) -> float | None:
    """USD con PRECIO_INPUT_USD_MTOK / PRECIO_OUTPUT_USD_MTOK (por millon de tokens); None si faltan."""
    try:
        pin = float(os.environ["PRECIO_INPUT_USD_MTOK"])
        pout = float(os.environ["PRECIO_OUTPUT_USD_MTOK"])
    except (KeyError, ValueError):
        return None
    return round(tokens["input"] * pin / 1e6 + tokens["output"] * pout / 1e6, 6)


# ------------------------------------------------------------------------------ despiece
def _media(rs: list[dict], clave: str) -> float | None:
    return sum(r[clave] for r in rs) / len(rs) if rs else None


def _placas_vs_cota(rs: list[dict]) -> dict:
    placas = sum(r["placas"] for r in rs)
    cota = sum(r["cota"] for r in rs)
    return {"placas": placas, "cota": cota, "exceso": placas - cota,
            "razon": placas / cota if cota else None}


def _bloque(rs: list[dict]) -> dict:
    """Métricas de un grupo de casos (golden o regresión)."""
    return {"n_casos": len(rs), "casos_calculados": sum(1 for r in rs if r["calculado"]),
            "exactitud_piezas": _media(rs, "exactitud_piezas"),
            "exactitud_cantos": _media(rs, "exactitud_cantos"),
            "placas_vs_cota": _placas_vs_cota(rs)}


async def evaluar_despiece(casos: list[dict], registro, catalogo, trazador: Trazador) -> dict:
    resultados = []
    ids: set[str] = set()
    for caso in casos:
        rid = uuid.uuid4().hex
        ids.add(rid)
        with usar_run_id(rid):
            resultados.append(await _caso_despiece(caso, registro, catalogo, trazador))
    # Golden: esperado calculado a mano. Regresión: esperado derivado del mismo motor (mide
    # estabilidad, no exactitud). El titular es la cifra golden.
    golden = _bloque([r for r in resultados if not r["derivado_del_motor"]])
    regresion = _bloque([r for r in resultados if r["derivado_del_motor"]])
    return {
        "n_casos": len(resultados),
        "exactitud_piezas": golden["exactitud_piezas"],
        "exactitud_cantos": golden["exactitud_cantos"],
        "golden": golden,
        "regresion": regresion,
        "placas_vs_cota": _placas_vs_cota(resultados),
        "casos_calculados": sum(1 for r in resultados if r["calculado"]),
        "sobrantes_total": sum(len(r["sobrantes"]) for r in resultados),
        "casos_con_sobrantes": [r["id"] for r in resultados if r["sobrantes"]],
        "casos": resultados,
        "_run_ids": ids,
    }


async def _llamar(registro, trazador: Trazador, nombre: str, args: dict, allowed: list[str]):
    inicio = time.perf_counter()
    res = await registro.execute(nombre, args, allowed)
    trazador.registrar("tool", tool=nombre, ok=res.ok, ms=round((time.perf_counter() - inicio) * 1000),
                       **({} if res.ok else {"error_codigos": res.error_codigos}))
    return res


async def _caso_despiece(caso: dict, registro, catalogo, trazador: Trazador) -> dict:
    base = {"id": caso["id"], "derivado_del_motor": caso["derivado_del_motor"],
            "estado": caso.get("estado"), "calculado": False, "exactitud_piezas": 0.0,
            "exactitud_cantos": 0.0, "faltantes": [], "sobrantes": [], "placas": 0, "cota": 0}
    res = await _llamar(registro, trazador, "calcular_despiece", {"espec": caso["espec"]},
                        ["calcular_despiece"])
    if not res.ok:
        return {**base, "error": res.error, "faltantes": caso["esperado"]}
    piezas = [Pieza.model_validate(p) for p in res.datos["piezas"]]
    cmp = comparar_piezas(piezas, caso["esperado"])
    corte = await _llamar(registro, trazador, "optimizar_corte", {"piezas": res.datos["piezas"]},
                          ["optimizar_corte"])
    placas = cota = 0
    if corte.ok:
        placas = sum(corte.datos["placas_por_material"].values())
        cota = await _cota_por_area(piezas, catalogo)
    return {**base, "calculado": True, **cmp, "placas": placas, "cota": cota,
            **({} if corte.ok else {"error_corte": corte.error})}


async def _cota_por_area(piezas: list[Pieza], catalogo, descuento_mm: float = 2) -> int:
    """Cota inferior de placas: sum(area de corte) / area de la placa, por material, redondeado arriba."""
    area: dict[str, float] = {}
    for p in piezas:
        a = p.largo_corte(descuento_mm) * p.ancho_corte(descuento_mm) * p.cantidad
        area[p.material] = area.get(p.material, 0.0) + a
    total = 0
    for material, a in area.items():
        placa = await catalogo.obtener_placa(material)
        total += max(1, math.ceil(a / (placa.largo * placa.ancho) - 1e-9))
    return total


# ------------------------------------------------------------------------------ conversaciones
def _verificar_clave_real() -> None:
    proveedor = os.getenv("LLM_PROVIDER", "gemini").lower().strip()
    var = CLAVES_API.get(proveedor)
    if var and not os.getenv(var):
        raise SystemExit(f"Falta {var}: la evaluacion con --llm real necesita la API key de "
                         f"{proveedor} (configurala en el entorno o en .env). "
                         "Para una corrida offline usa --llm fake.")


MAX_RESPUESTAS_SIMULADAS = 10

INSTRUCCIONES_USUARIO_SIMULADO = """Sos una persona sin conocimientos de carpinteria que quiere un \
mueble de melamina y conversa con un asistente de diseno. Recibis lo que vos pediste y la \
conversacion hasta ahora.
Reglas:
- Responde SOLO lo que pregunta el asistente, en una o dos frases, en espanol rioplatense.
- Las medidas y cantidades son exactamente las que pediste: no las cambies aunque el asistente \
sugiera otras; si te advierte algo, deci que preferis mantenerlas.
- Si te pregunta algo que no dijiste (colores, materiales, tipo de herraje, opciones), acepta lo \
que sugiere el asistente o elegi la opcion mas comun.
- No apruebes, rechaces ni abandones el diseno en el chat: eso se hace despues, cuando te muestren \
el despiece. Si el asistente ya tiene todo, pedile que calcule el despiece y te lo muestre.
Devolve JSON con el campo "mensaje"."""


class RespuestaSimulada(BaseModel):
    mensaje: str


async def _responder_como_usuario(simulador: LLM, conv: dict, transcripcion: list[dict]) -> str:
    # Sólo lo que dijo el usuario del guion: la descripción del caso adelanta la decisión
    # ("el usuario rechaza…") y el simulador la actuaba en el chat.
    dichos = [t["usuario"] for t in conv["turnos"] if "usuario" in t]
    payload = {"lo_que_pedi": dichos, "conversacion": transcripcion[-12:]}
    r = await decidir_con_reintento(simulador, INSTRUCCIONES_USUARIO_SIMULADO, payload,
                                    RespuestaSimulada)
    return r.mensaje


async def _dialogo_guionado(servicio, conv: dict) -> tuple[str | None, str, int, str | None, list]:
    """Modo fake: los turnos del guion se aplican tal cual (el FakeLLM ya sabe que responder)."""
    pid, estado, interacciones, error = None, "conversando", 0, None
    for turno in conv["turnos"]:
        if "usuario" in turno:
            r = await servicio.chatear(pid, turno["usuario"])
        elif estado == "esperando_aprobacion":
            r = await servicio.decidir(pid, turno["decision"], turno.get("comentario", ""))
        else:
            return pid, estado, interacciones, "decision_sin_revision", []
        pid, estado = r.proyecto_id, r.estado
        interacciones += 1
    return pid, estado, interacciones, error, []


async def _dialogo_simulado(servicio, conv: dict, simulador: LLM
                            ) -> tuple[str | None, str, int, str | None, list]:
    """Modo real: el agente pregunta lo que necesite y un usuario simulado le contesta segun el
    objetivo del caso; las decisiones del guion se aplican cuando el agente pide aprobacion."""
    usuarios = [t["usuario"] for t in conv["turnos"] if "usuario" in t]
    decisiones = [t for t in conv["turnos"] if "decision" in t]
    transcripcion: list[dict] = [{"rol": "usuario", "texto": usuarios[0]}]
    pid, estado, interacciones, simuladas = None, "conversando", 0, 0
    if not decisiones:
        # Consulta sin aprobar ni rechazar: se envían los turnos del guion y nada más; simular
        # al usuario lo empujaría a pedir un despiece que el caso no pide.
        try:
            for i, texto in enumerate(usuarios):
                if i:
                    transcripcion.append({"rol": "usuario", "texto": texto})
                r = await servicio.chatear(pid, texto)
                pid, estado, interacciones = r.proyecto_id, r.estado, interacciones + 1
                transcripcion.append({"rol": "asistente", "texto": r.respuesta})
        except Exception as e:  # noqa: BLE001
            return pid, estado, interacciones, f"{type(e).__name__}: {str(e)[:300]}", transcripcion
        return pid, estado, interacciones, None, transcripcion
    try:
        r = await servicio.chatear(None, usuarios[0])
        pid, estado, interacciones = r.proyecto_id, r.estado, 1
        transcripcion.append({"rol": "asistente", "texto": r.respuesta})
        while estado not in ("finalizado", "descartado"):
            if estado == "esperando_aprobacion":
                if not decisiones:
                    return pid, estado, interacciones, None, transcripcion
                d = decisiones.pop(0)
                transcripcion.append({"rol": "usuario",
                                      "texto": f"[{d['decision']}] {d.get('comentario', '')}"})
                r = await servicio.decidir(pid, d["decision"], d.get("comentario", ""))
            else:
                if simuladas >= MAX_RESPUESTAS_SIMULADAS:
                    return (pid, estado, interacciones, "sin_revision_tras_max_respuestas",
                            transcripcion)
                texto = await _responder_como_usuario(simulador, conv, transcripcion)
                simuladas += 1
                transcripcion.append({"rol": "usuario", "texto": texto})
                r = await servicio.chatear(pid, texto)
            pid, estado = r.proyecto_id, r.estado
            interacciones += 1
            transcripcion.append({"rol": "asistente", "texto": r.respuesta})
    except Exception as e:  # noqa: BLE001 - se conserva la transcripcion parcial
        return pid, estado, interacciones, f"{type(e).__name__}: {str(e)[:300]}", transcripcion
    return pid, estado, interacciones, None, transcripcion


async def _correr_conversacion(conv: dict, llm_modo: str, registro, trazador: Trazador,
                               tmp: Path, llm: LLM | None = None,
                               simulador: LLM | None = None) -> dict:
    if llm is None:
        llm = (FakeLLM([AccionAgente(**a) for a in conv["fake_script"]]) if llm_modo == "fake"
               else crear_llm_desde_env(trazador))
    if llm_modo == "real" and simulador is None:
        # trazas aparte: los tokens del usuario simulado no cuentan como costo del agente
        simulador = crear_llm_desde_env(Trazador(tmp / "usuario_simulado"))
    grafo = construir_grafo(llm, registro, InMemorySaver(), trazador)
    servicio = ServicioDiseno(grafo, ProyectosRepo(tmp / f"{conv['id']}.sqlite"))
    pid, estado, interacciones, error, transcripcion = None, "conversando", 0, None, []
    try:
        if llm_modo == "real":
            pid, estado, interacciones, error, transcripcion = await _dialogo_simulado(
                servicio, conv, simulador)
        else:
            pid, estado, interacciones, error, transcripcion = await _dialogo_guionado(servicio, conv)
    except Exception as e:  # noqa: BLE001 - un fallo se registra como conversacion fallida
        error = f"{type(e).__name__}: {e}"
    espec, valores, auditoria = None, {}, []
    if pid:
        valores = (await grafo.aget_state({"configurable": {"thread_id": pid}})).values
        auditoria = servicio.repo.auditoria(pid)
        # La espec que vale es la que usaron las tools (medidas en mm, anchos completados), no el
        # borrador del LLM ("80 cm", módulos sin ancho).
        espec = (valores.get("despiece") or {}).get("espec") or valores.get("espec")
    # En modo real sólo se exige lo que el usuario dijo; las demás elecciones son del agente.
    esperado = conv.get("esperado_real", conv["esperado"]) if llm_modo == "real" else conv["esperado"]
    espec_ok = espec_contiene(espec, esperado["espec"]) if esperado.get("espec") else True
    violaciones = violaciones_criticas(estado, bool(valores.get("planilla_csv")), auditoria)
    # Una violación crítica invalida el caso aunque haya llegado al estado esperado.
    exito = (estado == esperado["estado_final"] and espec_ok and error is None
             and not violaciones)
    res = {"id": conv["id"], "exito": exito, "estado_final": estado,
           "estado_esperado": esperado["estado_final"], "espec_ok": espec_ok,
           "interacciones": interacciones, "error": error, "evaluable": evaluable(error),
           "violaciones": violaciones,
           "auditoria": [e["evento"] + (f":{e['datos']['decision']}" if e["evento"] == "decision"
                                        else "") for e in auditoria],
           "espec_obtenida": espec}
    if transcripcion:
        res["transcripcion"] = [{**t, "texto": (t["texto"] or "")[:400]} for t in transcripcion]
    if pid:  # con Langfuse activo, el resultado queda como score de la sesión del proyecto
        obs().score("task_success", int(exito), sesion=pid, tipo_dato="BOOLEAN")
        obs().score("violaciones_criticas", len(violaciones), sesion=pid, tipo_dato="NUMERIC")
    return res


async def evaluar_conversaciones(convs: list[dict], llm_modo: str, registro, trazador: Trazador,
                                 desde: date) -> dict:
    resultados, ids = [], set()
    with tempfile.TemporaryDirectory() as tmp:
        for conv in convs:
            rid = uuid.uuid4().hex
            ids.add(rid)
            with usar_run_id(rid):
                resultados.append(await _correr_conversacion(conv, llm_modo, registro, trazador,
                                                             Path(tmp)))
    n = len(resultados)
    m = _metricas_trazas(_eventos(trazador, ids, desde))
    return {"n_conversaciones": n,
            "task_success": sum(r["exito"] for r in resultados) / n if n else 0.0,
            "cobertura": sum(r["evaluable"] for r in resultados) / n if n else 0.0,
            "violaciones_criticas": sum(len(r["violaciones"]) for r in resultados),
            "turnos_promedio": sum(r["interacciones"] for r in resultados) / n if n else 0.0,
            **m, "conversaciones": resultados}


# ------------------------------------------------------------------------------ salida
def _fmt(v, nd=1, suf="") -> str:
    return "n/d" if v is None else f"{v:.{nd}f}{suf}"


def _pct(v) -> str:
    return "n/d" if v is None else f"{v * 100:.1f} %"


def armar_resumen(res: dict) -> str:
    fake = res["llm"] == "fake"
    L = [f"# Resumen de evaluacion ({res['fecha']}, modo {res['modo']}, llm {res['llm']})", ""]
    if fake:
        L += ["> Corrida **fake/offline**: las decisiones del agente salen de un guion de FakeLLM "
              "(sin red ni tokens). Valida el motor, el grafo, las tools, la auditoria y las "
              "metricas, no la calidad del modelo (para eso esta `--llm real`).", ""]
    else:
        L += [f"Corrida real con `{os.getenv('LLM_PROVIDER', 'gemini')}`.", ""]
    d, c = res.get("despiece"), res.get("conversacion")
    if d:
        g, rg, pc = d["golden"], d["regresion"], d["placas_vs_cota"]

        def _cota(b):
            p = b["placas_vs_cota"]
            return f"{p['placas']} vs. {p['cota']} (exceso {p['exceso']}, razon {_fmt(p['razon'], 2)})"
        L += ["## Despiece (motor + optimizador)", "",
              f"- Casos: {d['n_casos']} ({d['casos_calculados']} calculados sin error)", "",
              f"**Casos golden (calculados a mano, confirmados por el autor): {g['n_casos']}** "
              "(cifra titular)", "",
              f"- Exactitud de piezas: {_pct(g['exactitud_piezas'])}",
              f"- Exactitud de cantos: {_pct(g['exactitud_cantos'])}",
              f"- Placas usadas vs. cota por area: {_cota(g)}", "",
              f"**Casos de regresión (derivados del motor): {rg['n_casos']}**. El esperado salio del "
              "mismo motor: miden que el despiece no cambie sin querer, no su exactitud.", "",
              f"- Exactitud de piezas: {_pct(rg['exactitud_piezas'])}",
              f"- Exactitud de cantos: {_pct(rg['exactitud_cantos'])}",
              f"- Placas usadas vs. cota por area: {_cota(rg)}", "",
              f"- Total placas usadas vs. cota por area: {pc['placas']} vs. {pc['cota']} "
              f"(exceso {pc['exceso']}, razon {_fmt(pc['razon'], 2)})",
              f"- Errores de tools: {d['errores_tools']['fallidas']} de {d['errores_tools']['llamadas']}", ""]
        L += [f"- Piezas sobrantes (obtenidas que no estaban en el esperado): {d['sobrantes_total']}", ""]
        mal = [r for r in d["casos"] if r["exactitud_piezas"] < 1 or not r["calculado"] or r["sobrantes"]]
        if mal:
            L += ["Casos con diferencias: " + ", ".join(
                r["id"] + (f" ({len(r['sobrantes'])} sobrantes)" if r["sobrantes"] else "") for r in mal), ""]
        L += ["| Caso | Tipo | Piezas | Cantos | Placas / cota |", "|---|---|---|---|---|"]
        L += [f"| {r['id']} | {'regresión' if r['derivado_del_motor'] else 'golden'} | "
              f"{_pct(r['exactitud_piezas'])} | {_pct(r['exactitud_cantos'])} | "
              f"{r['placas']} / {r['cota']} |" for r in d["casos"]]
        L.append("")
    if c:
        lat, tok, et = c["latencia_ms"], c["tokens"], c["errores_tools"]
        L += ["## Conversaciones (agente)", "",
              f"- Conversaciones: {c['n_conversaciones']}",
              f"- Task success (llega al estado esperado con la espec esperada): {_pct(c['task_success'])}",
              f"- Turnos promedio: {_fmt(c['turnos_promedio'], 2)}",
              f"- Latencia p50 / p95: {_fmt(lat['p50'], 0, ' ms')} / {_fmt(lat['p95'], 0, ' ms')} "
              f"(fuente: {lat['fuente']}, n={lat['n']})",
              f"- Tokens: {tok['input']} entrada / {tok['output']} salida en {tok['llamadas']} llamadas al LLM",
              f"- Errores de tools: {et['fallidas']} de {et['llamadas']} llamadas "
              f"({_pct(et['tasa'])}); errores del LLM: {c['errores_llm']}",
              f"- Cobertura (conversaciones evaluables): {_pct(c['cobertura'])}",
              f"- Violaciones criticas (planilla sin aprobacion, etc.): {c['violaciones_criticas']}",
              f"- Turnos que agotaron el limite de pasos: {c['turnos_limite_pasos']}",
              f"- Llamadas al LLM cortadas por timeout y reintentadas: {c.get('llm_timeouts', 0)} "
              "(su demora cuenta en la latencia)", ""]
        L += ["| Conversacion | Exito | Estado final | Interacciones | Auditoria HITL |",
              "|---|---|---|---|---|"]
        L += [f"| {r['id']} | {'si' if r['exito'] else 'NO'} | {r['estado_final']} | "
              f"{r['interacciones']} | {' > '.join(r['auditoria']) or '-'} |"
              for r in c["conversaciones"]]
        L.append("")
    gate = res.get("gate")
    if gate:
        L += [f"## Quality gate: {gate['decision']}", "",
              "Reglas no compensables: basta una en falso para bloquear.", "",
              "| Regla | Valor | Umbral | OK |", "|---|---|---|---|"]
        L += [f"| {r['regla']} | {r['valor']} | {r['umbral']} | {'si' if r['ok'] else 'NO'} |"
              for r in gate["reglas"]]
        L.append("")
    costo = res["costo_estimado_usd"]
    if fake:
        L.append("Costo estimado: n/a en corrida fake (no consume tokens).")
    elif costo is None:
        L.append("Costo estimado: n/d. Defini PRECIO_INPUT_USD_MTOK y PRECIO_OUTPUT_USD_MTOK "
                 "(USD por millon de tokens) para calcularlo.")
    else:
        L.append(f"Costo estimado: USD {costo:.4f}")
    L += ["", "Los casos golden (G*) fueron confirmados por el autor (2026-11-30): ver "
          "`docs/evaluacion/casos-golden-para-confirmar.md`.", ""]
    return "\n".join(L)


async def main(argv: list[str] | None = None) -> dict:
    ap = argparse.ArgumentParser(prog="evals.run_eval")
    ap.add_argument("--modo", choices=["despiece", "conversacion", "todo"], default="todo")
    ap.add_argument("--llm", choices=["fake", "real"], default="fake")
    ap.add_argument("--limite", type=int, default=None, help="usar solo los primeros N casos")
    ap.add_argument("--salida", type=Path, default=SALIDA)
    ap.add_argument("--dataset", type=Path, default=DATASET)
    ap.add_argument("--gate", action="store_true",
                    help="salir con codigo 1 si el quality gate da BLOCK (para CI)")
    a = ap.parse_args(argv)
    if a.llm == "real" and a.modo != "despiece":
        _verificar_clave_real()

    trazador = Trazador(Path(os.getenv("TRACES_DIR", "traces")) / "evals")
    desde = datetime.now(timezone.utc).date()
    catalogo = CatalogoLocalAsync(CatalogoLocal(CATALOGO))
    registro = crear_registro(catalogo)
    res: dict = {"modo": a.modo, "llm": a.llm, "fecha": desde.isoformat()}
    if a.modo in ("despiece", "todo"):
        casos = json.loads((a.dataset / "casos_despiece.json").read_text(encoding="utf-8"))["casos"]
        d = await evaluar_despiece(casos[:a.limite], registro, catalogo, trazador)
        d["errores_tools"] = _metricas_trazas(_eventos(trazador, d.pop("_run_ids"), desde))["errores_tools"]
        res["despiece"] = d
    tokens = {"input": 0, "output": 0, "llamadas": 0}
    if a.modo in ("conversacion", "todo"):
        convs = json.loads((a.dataset / "conversaciones.json").read_text(encoding="utf-8"))["conversaciones"]
        c = await evaluar_conversaciones(convs[:a.limite], a.llm, registro, trazador, desde)
        res["conversacion"] = c
        tokens = c["tokens"]
    res["costo_estimado_usd"] = costo_estimado(tokens) if "conversacion" in res else None
    res["gate"] = quality_gate(res)
    obs().flush()
    a.salida.mkdir(parents=True, exist_ok=True)
    (a.salida / f"{res['fecha']}_{a.modo}.json").write_text(
        json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    (a.salida / "resumen.md").write_text(armar_resumen(res), encoding="utf-8")
    print(f"Quality gate: {res['gate']['decision']}"
          + "".join(f"\n  - {r}" for r in res["gate"]["razones"]))
    if a.gate and res["gate"]["decision"] == "BLOCK":
        raise SystemExit(1)
    return res


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv()  # sólo al correr por CLI: los tests controlan su propio entorno
    asyncio.run(main())
