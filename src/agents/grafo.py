"""Grafo LangGraph del agente de diseño: agente (bucle LLM + tools) -> revisión HITL -> finalizar.

El LLM sólo decide la próxima acción (AccionAgente). Las medidas salen siempre de las tools;
los permisos de tools los fija el runtime (skill cargada), nunca el modelo.
"""
from __future__ import annotations

import json
import logging
import time
from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, interrupt

from src.agents.acciones import AccionAgente
from src.agents.estado import DisenoState
from src.agents.llm import LLM, decidir_con_reintento
from src.agents.skills import SKILLS, load_skill
from src.observabilidad.langfuse_obs import obs
from src.observabilidad.privacidad import describir_error
from src.observabilidad.trazas import Trazador
from src.tools.contratos import ResultadoTool
from src.tools.registro import ToolRegistry

logger = logging.getLogger(__name__)

MAX_PASOS = 8
VENTANA_MENSAJES = 20
LIMITE_CONTENIDO_TOOL = 1500

MSG_NO_PUDE = "No pude completar este paso; ¿me lo repetís con más detalle?"

TOOLS_SIN_TIPO = ["seleccionar_mueble", "buscar_catalogo", "sugerir_colores"]
TOOLS_FINALES = ["optimizar_corte", "exportar_planilla"]  # sólo las ejecuta el nodo finalizar
_TOOLS_CON_ESPEC = {"validar_diseno", "calcular_despiece"}
SKILL_COLORES = "colores"

PROMPT_BASE = """Sos un asistente que ayuda a diseñar muebles de melamina a personas que no son \
expertas (bajo mesadas, placards y vanitorys).

Reglas:
- Preguntá una sola cosa por vez, en lenguaje llano y sin jerga técnica; si una opción técnica \
importa, explicala en una frase y proponé un valor por defecto.
- Nunca inventes ni calcules medidas ni cantidades: todo número sale de las tools. Si te falta \
un dato, preguntalo.
- Copiá cada medida tal como la dijo el usuario, con su unidad (por ejemplo "1,20 m", "60 cm" o \
"900"): la tool la convierte a milímetros. No conviertas unidades ni hagas cuentas. Si el \
usuario da un número sin unidad, agregale la que se entiende por lo que dijo (si dijo "80 cm de \
ancho y 60 de fondo", el fondo es "60 cm"); si no queda claro, preguntá.
- Nunca propongas medidas calculadas por vos (alturas de cajones, anchos de módulo, puertas): si el \
usuario no las da, dejalas vacías y para cajones indicá sólo "n_cajones"; la tool las reparte.
- Dejá vacíos los anchos de los módulos salvo que el usuario los haya dicho: la tool reparte el \
ancho total. Nunca calcules anchos de módulos, tamaños de puertas ni frentes.
- Usá sólo las tools listadas abajo y nunca inventes códigos de placas o herrajes: buscalos en \
el catálogo.
- Si una tool devuelve un error, explicáselo al usuario con palabras simples y pedí lo que falte.
- Cuando el despiece ya esté calculado y el usuario parezca conforme, elegí proponer_revision.

En cada paso respondé con UNA acción:
- "preguntar": le escribís al usuario en "mensaje" y esperás su respuesta.
- "usar_tool": indicás "tool" y en "args_json" sus argumentos como texto JSON que cumple el \
parameters_schema de la tool (objetos anidados incluidos, p. ej. cada módulo es un objeto).
- "proponer_revision": mostrás el despiece para que el usuario lo apruebe, lo modifique o lo \
rechace."""


# ----------------------------------------------------------------------------- helpers
def tools_permitidas(tipo: str | None) -> list[str]:
    if tipo is None or tipo not in SKILLS:
        return list(TOOLS_SIN_TIPO)
    permitidas = list(load_skill(tipo).allowed_tools)
    if "seleccionar_mueble" not in permitidas:
        permitidas.append("seleccionar_mueble")
    return [t for t in permitidas if t not in TOOLS_FINALES]


def _recortar(contenido: Any, limite: int = LIMITE_CONTENIDO_TOOL) -> Any:
    texto = contenido if isinstance(contenido, str) else json.dumps(
        contenido, ensure_ascii=False, default=str)
    if len(texto) <= limite:
        return contenido
    return texto[:limite] + f"… (truncado, {len(texto)} caracteres)"


def _para_llm(m: dict) -> dict:
    """Los datos completos quedan en el estado; al LLM le llega una versión acotada."""
    if m.get("rol") != "tool":
        return m
    return {**m, "contenido": _recortar(m.get("contenido"))}


def _num(v: float) -> str:
    return f"{float(v):g}"


_LADOS = (("L1", "canto_l1"), ("L2", "canto_l2"), ("A1", "canto_a1"), ("A2", "canto_a2"))


def _cantos(p: dict) -> str:
    """Lados con canto (L: a lo largo de la pieza, A: a lo ancho)."""
    return " ".join(n for n, k in _LADOS if p.get(k)) or "sin canto"


def resumen_revision(despiece: dict) -> dict:
    nombres = despiece.get("placas") or {}

    def placa(codigo: str) -> str:
        return f"{nombres[codigo]} ({codigo})" if nombres.get(codigo) else codigo

    grupos: dict[tuple, int] = {}
    for p in despiece.get("piezas") or []:
        clave = (p["designacion"], p["largo_final"], p["ancho_final"], p["espesor"],
                 _cantos(p), p["material"])
        grupos[clave] = grupos.get(clave, 0) + int(p["cantidad"])
    piezas = [{"designacion": d, "cantidad": c,
               "medidas": f"{_num(l)} × {_num(a)} × {_num(e)} mm", "cantos": cantos,
               "material": placa(mat)}
              for (d, l, a, e, cantos, mat), c in grupos.items()]
    return {"piezas": piezas,
            "herrajes": list(despiece.get("herrajes") or []),
            "advertencias": list(despiece.get("advertencias") or []),
            "placas": sorted({placa(k[-1]) for k in grupos})}


def resumen_para_llm(despiece: dict | None) -> dict | None:
    """Versión compacta del despiece para el payload del LLM (el completo queda en el estado)."""
    if not despiece:
        return None
    piezas = despiece.get("piezas") or []
    return {"n_piezas": sum(int(p.get("cantidad") or 0) for p in piezas),
            "tipos_de_pieza": len(piezas),
            "materiales": sorted({p["material"] for p in piezas}),
            "herrajes": len(despiece.get("herrajes") or []),
            "advertencias": list(despiece.get("advertencias") or [])}


def normalizar_decision(crudo: Any) -> tuple[str, str]:
    """aprobar|modificar|rechazar; cualquier otra cosa es 'modificar' con el texto como comentario."""
    if isinstance(crudo, dict):
        decision = crudo.get("decision")
        comentario = str(crudo.get("comentario") or "").strip()
        if decision in ("aprobar", "modificar", "rechazar"):
            return decision, comentario
        return "modificar", comentario or json.dumps(crudo, ensure_ascii=False, default=str)
    return "modificar", str(crudo if crudo is not None else "").strip()


def _resumen_corte(datos: dict) -> str:
    por_material = datos.get("placas_por_material") or {}
    placas = ", ".join(f"{n} de {mat}" for mat, n in por_material.items())
    pct = float(datos.get("aprovechamiento_global") or 0) * 100  # el optimizador da una fracción
    metros = (datos.get("resumen") or {}).get("metros_canto")
    texto = f"¡Listo! Ya tenés la planilla de corte. Placas necesarias: {placas or 'ninguna'}"
    texto += f" (aprovechamiento {pct:.0f} %)."
    if metros is not None:
        texto += f" Canto total: {_num(metros)} m."
    return texto


# ----------------------------------------------------------------------------- grafo
def construir_grafo(llm: LLM, registro: ToolRegistry, checkpointer,
                    trazador: Trazador | None = None) -> CompiledStateGraph:

    def trazar(evento: str, **datos) -> None:
        if trazador is not None:
            trazador.registrar(evento, **datos)

    async def ejecutar(nombre: str, args: dict, allowed: list[str]) -> ResultadoTool:
        inicio = time.perf_counter()
        with obs().observacion(nombre, "tool") as o:
            res = await registro.execute(nombre, args, allowed)
            ms = round((time.perf_counter() - inicio) * 1000)
            extra = {} if res.ok else {"error_codigos": res.error_codigos}
            o.update(metadata={"ok": res.ok, "ms": ms, **extra},
                     level=None if res.ok else "WARNING")
        trazar("tool", tool=nombre, ok=res.ok, ms=ms, **extra)
        return res

    async def agente(state: DisenoState) -> dict:
        inicio = time.perf_counter()
        historial = list(state.get("mensajes") or [])
        tipo = state.get("tipo")
        espec = state.get("espec")
        despiece = state.get("despiece")
        despiece_cambio = False
        nuevos: list[dict] = []
        estado = "conversando"
        pasos = 0  # se reinicia en cada turno del agente
        agoto_pasos = False

        while pasos < MAX_PASOS:
            allowed = tools_permitidas(tipo)
            partes = [PROMPT_BASE]
            if tipo in SKILLS and tipo != SKILL_COLORES:
                partes.append(load_skill(tipo).context())
                # La skill de colores acompaña a la del mueble (sugerir_colores está permitida).
                partes.append(load_skill(SKILL_COLORES).context())
            partes.append("TOOLS DISPONIBLES:\n" + json.dumps(
                registro.describe(allowed), ensure_ascii=False))
            payload = {
                "mensajes": [_para_llm(m) for m in (historial + nuevos)[-VENTANA_MENSAJES:]],
                "tipo": tipo, "espec": espec, "despiece": resumen_para_llm(despiece),
            }
            pasos += 1
            try:
                accion = await decidir_con_reintento(llm, "\n\n".join(partes), payload, AccionAgente)
            except Exception as e:  # noqa: BLE001 - un fallo del LLM nunca rompe la conversación
                # Sólo metadatos: el texto de la excepción puede traer contenido o claves.
                logger.warning("El LLM falló en el paso %d: %s", pasos, describir_error(e))
                trazar("llm_fallo", **describir_error(e))
                nuevos.append({"rol": "asistente", "contenido": MSG_NO_PUDE})
                break

            if accion.accion == "preguntar":
                nuevos.append({"rol": "asistente",
                               "contenido": accion.mensaje or "¿Me contás un poco más?"})
                break

            if accion.accion == "proponer_revision":
                if despiece:
                    if accion.mensaje:
                        nuevos.append({"rol": "asistente", "contenido": accion.mensaje})
                    estado = "esperando_aprobacion"
                    break
                nuevos.append({"rol": "tool", "tool": "proponer_revision", "ok": False,
                               "contenido": "Todavía no hay despiece calculado: calculalo con "
                                            "calcular_despiece antes de proponer la revisión."})
                continue

            # usar_tool
            if not accion.tool:
                nuevos.append({"rol": "tool", "tool": None, "ok": False,
                               "contenido": "Falta el nombre de la tool en la acción usar_tool."})
                continue
            res = await ejecutar(accion.tool, accion.args, allowed)
            nuevos.append({"rol": "tool", "tool": accion.tool, "ok": res.ok,
                           "contenido": res.datos if res.ok else res.error})
            if accion.tool == "seleccionar_mueble" and res.ok:
                nuevo_tipo = res.datos["tipo"]
                if tipo is not None and nuevo_tipo != tipo:
                    espec, despiece, despiece_cambio = None, None, True
                tipo = nuevo_tipo
            if accion.tool in _TOOLS_CON_ESPEC and isinstance(accion.args.get("espec"), dict):
                if accion.args["espec"] != espec:
                    espec = accion.args["espec"]
                    if despiece is not None:
                        despiece, despiece_cambio = None, True
                if accion.tool == "calcular_despiece" and res.ok:
                    despiece, despiece_cambio = res.datos, True
        else:
            agoto_pasos = True  # métrica de trayectoria: el agente dio vueltas sin resolver
            nuevos.append({"rol": "asistente", "contenido": MSG_NO_PUDE})

        trazar("turno", pasos=pasos, estado=estado, agoto_pasos=agoto_pasos,
               ms=round((time.perf_counter() - inicio) * 1000))
        salida: dict = {"mensajes": nuevos, "tipo": tipo, "espec": espec, "despiece": despiece,
                        "estado": estado, "pasos": pasos}
        if despiece_cambio:  # las salidas anteriores ya no corresponden al despiece
            salida.update(resultado_corte=None, planilla_csv=None, herrajes_csv=None,
                          planos_svg=None)
        return salida

    def ruta_agente(state: DisenoState) -> str:
        return "revision" if state.get("estado") == "esperando_aprobacion" else END

    def revision(state: DisenoState) -> Command:
        # Al reanudar, este nodo se re-ejecuta desde el principio: nada con efectos antes del interrupt.
        crudo = interrupt({"resumen": resumen_revision(state.get("despiece") or {})})
        decision, comentario = normalizar_decision(crudo)
        trazar("revision", decision=decision)
        obs().score("decision_humana", decision, tipo_dato="CATEGORICAL")
        if decision == "aprobar":
            return Command(goto="finalizar")
        if decision == "rechazar":
            return Command(goto=END, update={
                "estado": "descartado",
                "mensajes": [{"rol": "asistente", "contenido": "Listo, descarté este diseño."}]})
        return Command(goto="agente", update={
            "estado": "conversando",
            "mensajes": [{"rol": "usuario",
                          "contenido": comentario or "Quiero hacer cambios en el diseño."}]})

    async def finalizar(state: DisenoState) -> dict:
        despiece = state.get("despiece") or {}
        piezas = despiece.get("piezas") or []
        if not piezas:
            return {"estado": "conversando", "mensajes": [{"rol": "asistente", "contenido":
                    "Todavía no hay un despiece para cortar. Sigamos con el diseño."}]}
        oc = await ejecutar("optimizar_corte", {"piezas": piezas}, TOOLS_FINALES)
        if not oc.ok:
            return {"estado": "conversando", "mensajes": [{"rol": "asistente", "contenido":
                    f"No pude armar el plan de corte: {oc.error}. "
                    "Revisemos el diseño: contame qué querés cambiar."}]}
        resultado = {k: v for k, v in oc.datos.items() if k != "resumen"}
        ex = await ejecutar("exportar_planilla", {"piezas": piezas,
                            "herrajes": despiece.get("herrajes"), "resultado": resultado},
                            TOOLS_FINALES)
        if not ex.ok:
            return {"estado": "conversando", "mensajes": [{"rol": "asistente", "contenido":
                    f"No pude generar la planilla: {ex.error}. Revisemos el diseño."}]}
        return {"estado": "finalizado", "resultado_corte": oc.datos,
                "planilla_csv": ex.datos["planilla_csv"],
                "herrajes_csv": ex.datos.get("herrajes_csv"),
                "planos_svg": ex.datos.get("planos_svg"),
                "mensajes": [{"rol": "asistente", "contenido": _resumen_corte(oc.datos)}]}

    builder = StateGraph(DisenoState)
    builder.add_node("agente", agente)
    builder.add_node("revision", revision, destinations=("agente", "finalizar", END))
    builder.add_node("finalizar", finalizar)
    builder.add_edge(START, "agente")
    builder.add_conditional_edges("agente", ruta_agente, ["revision", END])
    builder.add_edge("finalizar", END)
    return builder.compile(checkpointer=checkpointer)
