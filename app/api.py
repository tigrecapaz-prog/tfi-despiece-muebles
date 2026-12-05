"""API HTTP del agente de diseño (FastAPI)."""
from __future__ import annotations

import asyncio
import logging
import os
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import Response
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from pydantic import BaseModel

from src.agents.grafo import construir_grafo
from src.agents.llm import crear_llm_desde_env
from src.agents.servicio import (ConflictoEstado, ProyectoInexistente, RespuestaChat,
                                 ServicioDiseno)
from src.memory.proyectos import ProyectosRepo
from src.observabilidad.langfuse_obs import obs
from src.observabilidad.trazas import Trazador, nuevo_run_id, usar_run_id
from src.tools.catalogo_mcp import CatalogoMCP
from src.tools.registro import crear_registro


logger = logging.getLogger(__name__)
MSG_NO_DISPONIBLE = "El servicio del agente no está disponible"
MSG_ERROR = "Ocurrió un error interno; intentá de nuevo."


class PeticionChat(BaseModel):
    proyecto_id: str | None = None
    mensaje: str


class PeticionAprobacion(BaseModel):
    decision: Literal["aprobar", "modificar", "rechazar"]
    comentario: str = ""


async def _construir_servicio(stack: AsyncExitStack) -> ServicioDiseno:
    load_dotenv()
    db = Path(os.getenv("DB_PATH", "data/app.sqlite"))
    db.parent.mkdir(parents=True, exist_ok=True)
    trazador = Trazador(Path(os.getenv("TRACES_DIR", "traces")))
    # Lo que puede fallar sin recursos abiertos va primero; el saver (conexión SQLite) al final.
    llm = crear_llm_desde_env(trazador)
    registro = crear_registro(CatalogoMCP(
        os.getenv("MCP_CATALOGO_URL", "http://127.0.0.1:8001/mcp")))
    local = AsyncExitStack()
    try:
        checkpointer = await local.enter_async_context(
            AsyncSqliteSaver.from_conn_string(str(db)))
        servicio = ServicioDiseno(construir_grafo(llm, registro, checkpointer, trazador),
                                  ProyectosRepo(db))
    except BaseException:
        await local.aclose()
        raise
    stack.push_async_callback(local.aclose)
    return servicio


@asynccontextmanager
async def lifespan(app: FastAPI):
    # El servicio real se arma la primera vez que se pide (sin red ni claves al arrancar);
    # los tests sobreescriben get_servicio y nunca lo construyen.
    app.state.servicio = None
    app.state.stack = AsyncExitStack()
    app.state.lock = asyncio.Lock()
    try:
        yield
    finally:
        await app.state.stack.aclose()
        obs().flush()  # no-op sin Langfuse


app = FastAPI(title="Agente de despiece de muebles", lifespan=lifespan)


async def get_servicio(request: Request) -> ServicioDiseno:
    st = request.app.state
    if st.servicio is None:
        async with st.lock:
            if st.servicio is None:
                try:
                    st.servicio = await _construir_servicio(st.stack)
                except Exception:
                    logger.exception("No se pudo construir el servicio del agente")
                    raise HTTPException(503, MSG_NO_DISPONIBLE) from None
    return st.servicio


Servicio = Depends(get_servicio)


async def _correr(coro):
    try:
        with usar_run_id(nuevo_run_id()):
            return await coro
    except ProyectoInexistente:
        raise HTTPException(404, "Proyecto inexistente") from None
    except ConflictoEstado as e:
        raise HTTPException(409, str(e)) from None
    except HTTPException:
        raise
    except Exception:
        logger.exception("Error inesperado procesando la petición")
        raise HTTPException(500, MSG_ERROR) from None


@app.post("/api/chat", response_model=RespuestaChat)
async def chat(p: PeticionChat, servicio: ServicioDiseno = Servicio):
    return await _correr(servicio.chatear(p.proyecto_id, p.mensaje))


@app.post("/api/proyectos/{proyecto_id}/aprobacion", response_model=RespuestaChat)
async def aprobacion(proyecto_id: str, p: PeticionAprobacion, servicio: ServicioDiseno = Servicio):
    return await _correr(servicio.decidir(proyecto_id, p.decision, p.comentario))


@app.get("/api/proyectos")
async def listar(servicio: ServicioDiseno = Servicio):
    async def _listar():
        return servicio.repo.listar()
    return await _correr(_listar())


@app.get("/api/proyectos/{proyecto_id}")
async def obtener(proyecto_id: str, servicio: ServicioDiseno = Servicio):
    return await _correr(servicio.estado(proyecto_id))


@app.get("/api/proyectos/{proyecto_id}/auditoria")
async def auditoria(proyecto_id: str, servicio: ServicioDiseno = Servicio):
    """Registro de las decisiones humanas del proyecto, en orden (sólo lectura)."""
    return await _correr(servicio.auditoria(proyecto_id))


def _csv(contenido: str, nombre: str) -> Response:
    return Response(
        content=b"\xef\xbb\xbf" + contenido.encode("utf-8"),  # BOM: Excel lo abre como UTF-8
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{nombre}"'})


@app.get("/api/proyectos/{proyecto_id}/planilla.csv")
async def planilla(proyecto_id: str, servicio: ServicioDiseno = Servicio):
    csv = await _correr(servicio.planilla(proyecto_id))
    if not csv:
        raise HTTPException(404, "El proyecto todavía no tiene planilla")
    return _csv(csv, f"planilla-{proyecto_id}.csv")


@app.get("/api/proyectos/{proyecto_id}/herrajes.csv")
async def herrajes(proyecto_id: str, servicio: ServicioDiseno = Servicio):
    csv = await _correr(servicio.herrajes(proyecto_id))
    if not csv:
        raise HTTPException(404, "El proyecto todavía no tiene lista de herrajes")
    return _csv(csv, f"herrajes-{proyecto_id}.csv")


@app.get("/api/proyectos/{proyecto_id}/planos")
async def planos(proyecto_id: str, servicio: ServicioDiseno = Servicio):
    datos = await _correr(servicio.planos(proyecto_id))
    if datos is None:
        raise HTTPException(404, "El proyecto todavía no tiene planos de corte")
    return datos
