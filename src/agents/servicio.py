"""Servicio de diseño: orquesta el grafo y el índice de proyectos para la API."""
from __future__ import annotations

from langgraph.types import Command
from pydantic import BaseModel

from src.memory.proyectos import ProyectosRepo

MSG_ESPERA_APROBACION = ("El proyecto espera tu aprobación: aprobá, modificá o rechazá el "
                         "despiece.")
MSG_NO_ESPERA = "El proyecto no está esperando aprobación."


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

    async def _cerrar_turno(self, proyecto_id: str, resultado: dict) -> RespuestaChat:
        resumen = None
        if resultado.get("__interrupt__"):
            resumen = resultado["__interrupt__"][0].value.get("resumen")
        estado = (await self.grafo.aget_state(self._cfg(proyecto_id))).values
        asistente = [m["contenido"] for m in estado.get("mensajes", [])
                     if m.get("rol") == "asistente"]
        nombre = estado.get("estado", "conversando")
        if resumen is not None:
            nombre = "esperando_aprobacion"
        self.repo.actualizar(proyecto_id, nombre, resumen)
        return RespuestaChat(proyecto_id=proyecto_id, respuesta=asistente[-1] if asistente else "",
                             estado=nombre, resumen=resumen)

    async def chatear(self, proyecto_id: str | None, mensaje: str) -> RespuestaChat:
        if proyecto_id is None:
            proyecto_id = self.repo.crear(mensaje.strip()[:60] or "Proyecto nuevo")
        elif self._existente(proyecto_id)["estado"] == "esperando_aprobacion":
            raise ConflictoEstado(MSG_ESPERA_APROBACION)
        entrada = {"mensajes": [{"rol": "usuario", "contenido": mensaje}]}
        resultado = await self.grafo.ainvoke(entrada, self._cfg(proyecto_id))
        return await self._cerrar_turno(proyecto_id, resultado)

    async def decidir(self, proyecto_id: str, decision: str, comentario: str = "") -> RespuestaChat:
        if self._existente(proyecto_id)["estado"] != "esperando_aprobacion":
            raise ConflictoEstado(MSG_NO_ESPERA)
        resultado = await self.grafo.ainvoke(
            Command(resume={"decision": decision, "comentario": comentario}),
            self._cfg(proyecto_id))
        return await self._cerrar_turno(proyecto_id, resultado)

    async def estado(self, proyecto_id: str) -> dict:
        return self._existente(proyecto_id)

    async def planilla(self, proyecto_id: str) -> str | None:
        self._existente(proyecto_id)
        valores = (await self.grafo.aget_state(self._cfg(proyecto_id))).values
        return valores.get("planilla_csv")
