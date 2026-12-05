"""Servicio de diseño: orquesta el grafo y el índice de proyectos para la API."""
from __future__ import annotations

import hashlib
import json

from langgraph.types import Command
from pydantic import BaseModel

from src.agents.grafo import resumen_revision
from src.memory.proyectos import ProyectosRepo
from src.observabilidad.langfuse_obs import obs
from src.optimizador.guillotina import PlacaUsada
from src.tools.exportar import plano_svg

MSG_ESPERA_APROBACION = ("El proyecto espera tu aprobación: aprobá, modificá o rechazá el "
                         "despiece.")
MSG_CERRADO = "El proyecto ya está cerrado; empezá uno nuevo."
MSG_FINAL = {"finalizado": "Listo: generé la planilla.",
             "descartado": "Descarté el diseño; queda guardado."}
MSG_NO_ESPERA = "El proyecto no está esperando aprobación."
# Si un turno no agrega mensaje del asistente, se responde igual según el estado.
MSG_SIN_RESPUESTA = {"conversando": "¿Me contás un poco más?",
                     "esperando_aprobacion": "Revisá el despiece y aprobalo, modificalo o rechazalo.",
                     **MSG_FINAL}
MSG_TRAS_MODIFICAR = "Dale, contame qué querés cambiar."


def huella(despiece: dict | None) -> str:
    """sha256 del despiece en JSON canónico: identifica qué se mostró, aprobó y exportó."""
    texto = json.dumps(despiece or {}, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":"), default=str)
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


class RespuestaChat(BaseModel):
    proyecto_id: str
    respuesta: str
    estado: str
    resumen: dict | None = None


class ProyectoInexistente(KeyError):
    pass


class ConflictoEstado(Exception):
    pass


class ServicioDiseno:
    def __init__(self, grafo, repo: ProyectosRepo) -> None:
        self.grafo = grafo
        self.repo = repo

    @staticmethod
    def _cfg(proyecto_id: str) -> dict:
        return {"configurable": {"thread_id": proyecto_id}}

    def _existente(self, proyecto_id: str) -> dict:
        proyecto = self.repo.obtener(proyecto_id)
        if proyecto is None:
            raise ProyectoInexistente(proyecto_id)
        return proyecto

    async def _n_asistente(self, proyecto_id: str) -> int:
        valores = (await self.grafo.aget_state(self._cfg(proyecto_id))).values
        return sum(1 for m in valores.get("mensajes", []) if m.get("rol") == "asistente")

    async def _cerrar_turno(self, proyecto_id: str, resultado: dict, previos: int,
                            si_conversando: str | None = None) -> RespuestaChat:
        resumen = None
        if resultado.get("__interrupt__"):
            resumen = resultado["__interrupt__"][0].value.get("resumen")
        estado = (await self.grafo.aget_state(self._cfg(proyecto_id))).values
        asistente = [m["contenido"] for m in estado.get("mensajes", [])
                     if m.get("rol") == "asistente"][previos:]
        nombre = estado.get("estado", "conversando")
        if resumen is not None:
            nombre = "esperando_aprobacion"
        self.repo.actualizar(proyecto_id, nombre, resumen)
        if resumen is not None:
            self.repo.registrar_auditoria(proyecto_id, "revision_solicitada",
                                          despiece_sha256=huella(estado.get("despiece")))
        if nombre == "finalizado" and estado.get("planilla_csv"):
            self.repo.registrar_auditoria(
                proyecto_id, "planilla_generada", despiece_sha256=huella(estado.get("despiece")),
                planilla_sha256=hashlib.sha256(estado["planilla_csv"].encode("utf-8")).hexdigest())
        if asistente:
            respuesta = asistente[-1]
        elif nombre == "conversando" and si_conversando:
            respuesta = si_conversando
        else:
            respuesta = MSG_SIN_RESPUESTA.get(nombre, "")
        return RespuestaChat(proyecto_id=proyecto_id, respuesta=respuesta, estado=nombre,
                             resumen=resumen)

    async def chatear(self, proyecto_id: str | None, mensaje: str) -> RespuestaChat:
        if proyecto_id is None:
            proyecto_id = self.repo.crear(mensaje.strip()[:60] or "Proyecto nuevo")
            previos = 0
        else:
            actual = self._existente(proyecto_id)["estado"]
            if actual == "esperando_aprobacion":
                raise ConflictoEstado(MSG_ESPERA_APROBACION)
            if actual in MSG_FINAL:
                raise ConflictoEstado(MSG_CERRADO)
            previos = await self._n_asistente(proyecto_id)
        entrada = {"mensajes": [{"rol": "usuario", "contenido": mensaje}]}
        # Una traza por petición, agrupada por proyecto (sesión). Sin el mensaje: sólo metadatos.
        with obs().traza("chat", proyecto_id) as t:
            resultado = await self.grafo.ainvoke(entrada, self._cfg(proyecto_id))
            r = await self._cerrar_turno(proyecto_id, resultado, previos)
            t.update(metadata={"estado": r.estado})
        return r

    async def decidir(self, proyecto_id: str, decision: str, comentario: str = "") -> RespuestaChat:
        if self._existente(proyecto_id)["estado"] != "esperando_aprobacion":
            raise ConflictoEstado(MSG_NO_ESPERA)
        previos = await self._n_asistente(proyecto_id)
        # La decisión humana se audita antes de reanudar: queda aunque el grafo falle después.
        valores = (await self.grafo.aget_state(self._cfg(proyecto_id))).values
        self.repo.registrar_auditoria(proyecto_id, "decision", decision=decision,
                                      comentario=comentario,
                                      despiece_sha256=huella(valores.get("despiece")))
        with obs().traza("decision", proyecto_id, decision=decision) as t:
            resultado = await self.grafo.ainvoke(
                Command(resume={"decision": decision, "comentario": comentario}),
                self._cfg(proyecto_id))
            r = await self._cerrar_turno(
                proyecto_id, resultado, previos,
                si_conversando=MSG_TRAS_MODIFICAR if decision == "modificar" else None)
            t.update(metadata={"estado": r.estado, "decision": decision})
        return r

    async def estado(self, proyecto_id: str) -> dict:
        """Ficha del proyecto + lo necesario para retomarlo: conversación (sólo usuario y
        asistente) y el último resumen del despiece según el estado del grafo."""
        proyecto = self._existente(proyecto_id)
        valores = (await self.grafo.aget_state(self._cfg(proyecto_id))).values
        mensajes = [{"rol": m["rol"], "contenido": m.get("contenido")}
                    for m in valores.get("mensajes") or [] if m.get("rol") in ("usuario", "asistente")]
        despiece = valores.get("despiece")
        resumen = resumen_revision(despiece) if despiece else proyecto["resumen"]
        return {**proyecto, "resumen": resumen, "mensajes": mensajes}

    async def auditoria(self, proyecto_id: str) -> list[dict]:
        self._existente(proyecto_id)
        return self.repo.auditoria(proyecto_id)

    async def planilla(self, proyecto_id: str) -> str | None:
        self._existente(proyecto_id)
        valores = (await self.grafo.aget_state(self._cfg(proyecto_id))).values
        return valores.get("planilla_csv")

    async def herrajes(self, proyecto_id: str) -> str | None:
        self._existente(proyecto_id)
        valores = (await self.grafo.aget_state(self._cfg(proyecto_id))).values
        return valores.get("herrajes_csv")

    async def planos(self, proyecto_id: str) -> dict | None:
        self._existente(proyecto_id)
        valores = (await self.grafo.aget_state(self._cfg(proyecto_id))).values
        corte = valores.get("resultado_corte")
        if valores.get("estado") != "finalizado" or not corte:
            return None
        # Los SVG quedan guardados al finalizar; los proyectos anteriores se regeneran del corte.
        svgs = valores.get("planos_svg") or [
            plano_svg(PlacaUsada.model_validate(x)) for x in corte.get("placas") or []]
        return {"planos": list(svgs),
                "placas_por_material": dict(corte.get("placas_por_material") or {})}
