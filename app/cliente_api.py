"""Cliente HTTP de la API del agente (lo usa la interfaz Streamlit)."""
from __future__ import annotations

import os

import httpx

TIMEOUT_CHAT = 180.0  # un turno puede encadenar varias llamadas al LLM y a las tools
TIMEOUT_CORTO = 15.0


class ErrorAPI(Exception):
    """Error legible para mostrar al usuario (nunca un stack trace)."""


def _url(base_url: str | None) -> str:
    return (base_url or os.getenv("API_URL", "http://127.0.0.1:8000")).rstrip("/")


def _detalle(r: httpx.Response) -> str:
    try:
        d = r.json().get("detail")
        if isinstance(d, str) and d:
            return d
    except Exception:
        pass
    return f"El servidor respondió con un error ({r.status_code})."


def _pedir(metodo: str, ruta: str, base_url: str | None, timeout: float,
           transport: httpx.BaseTransport | None = None, **kw) -> httpx.Response:
    base = _url(base_url)
    try:
        with httpx.Client(base_url=base, timeout=timeout, transport=transport) as c:
            r = c.request(metodo, ruta, **kw)
    except httpx.ConnectError:
        raise ErrorAPI(f"No me pude conectar con el servidor del agente (API_URL={base})") from None
    except httpx.TimeoutException:
        raise ErrorAPI("El servidor tardó demasiado en responder; intentá de nuevo.") from None
    except httpx.HTTPError:
        raise ErrorAPI(f"Falló la comunicación con el servidor del agente (API_URL={base})") from None
    if r.status_code >= 400:
        raise ErrorAPI(_detalle(r))
    return r


def enviar_mensaje(proyecto_id: str | None, mensaje: str, base_url: str | None = None,
                   transport: httpx.BaseTransport | None = None) -> dict:
    cuerpo = {"proyecto_id": proyecto_id, "mensaje": mensaje}
    return _pedir("POST", "/api/chat", base_url, TIMEOUT_CHAT, transport, json=cuerpo).json()


def enviar_decision(proyecto_id: str, decision: str, comentario: str = "",
                    base_url: str | None = None,
                    transport: httpx.BaseTransport | None = None) -> dict:
    cuerpo = {"decision": decision, "comentario": comentario}
    return _pedir("POST", f"/api/proyectos/{proyecto_id}/aprobacion", base_url, TIMEOUT_CHAT,
                  transport, json=cuerpo).json()


def listar_proyectos(base_url: str | None = None,
                     transport: httpx.BaseTransport | None = None) -> list[dict]:
    return _pedir("GET", "/api/proyectos", base_url, TIMEOUT_CORTO, transport).json()


def obtener_proyecto(proyecto_id: str, base_url: str | None = None,
                     transport: httpx.BaseTransport | None = None) -> dict:
    """Ficha del proyecto con "mensajes" y "resumen" para retomarlo."""
    return _pedir("GET", f"/api/proyectos/{proyecto_id}", base_url, TIMEOUT_CORTO,
                  transport).json()


def descargar_planilla(proyecto_id: str, base_url: str | None = None,
                       transport: httpx.BaseTransport | None = None) -> bytes:
    return _pedir("GET", f"/api/proyectos/{proyecto_id}/planilla.csv", base_url, TIMEOUT_CORTO,
                  transport).content


def descargar_herrajes(proyecto_id: str, base_url: str | None = None,
                       transport: httpx.BaseTransport | None = None) -> bytes:
    return _pedir("GET", f"/api/proyectos/{proyecto_id}/herrajes.csv", base_url, TIMEOUT_CORTO,
                  transport).content


def obtener_planos(proyecto_id: str, base_url: str | None = None,
                   transport: httpx.BaseTransport | None = None) -> dict:
    """Devuelve {"planos": [svg, ...], "placas_por_material": {...}}."""
    return _pedir("GET", f"/api/proyectos/{proyecto_id}/planos", base_url, TIMEOUT_CORTO,
                  transport).json()
