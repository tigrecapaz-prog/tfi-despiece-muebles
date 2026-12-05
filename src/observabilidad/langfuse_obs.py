"""Observabilidad opcional con Langfuse (SDK v5), instrumentada a mano y sin contenido.

Apagada por defecto: sólo se activa con LANGFUSE_PUBLIC_KEY y LANGFUSE_SECRET_KEY definidas y
LANGFUSE_ENABLED distinto de false/0/no. Sin claves todo es no-op y el SDK ni se importa.

Qué se manda: una traza por petición (chat o decisión) agrupada en la sesión = id del
proyecto, con observaciones `agent` (el turno), `tool` (cada tool) y `generation` (cada llamada
al LLM: modelo y tokens). Sólo metadatos —estado, ok, ms, códigos de error, tokens—: nunca el
mensaje del usuario, la respuesta del LLM ni los argumentos de las tools (no se pasa `input` ni
`output`). Como defensa extra, `mask` redacta claves del entorno y sólo se exportan los spans
propios (no los que otras librerías instrumenten por OpenTelemetry con contenido adentro).

El JSONL local (Trazador) sigue siendo la fuente de las métricas de evaluación; Langfuse suma
la vista de trazas, sesiones y scores en una UI.
"""
from __future__ import annotations

import logging
import os
from contextlib import contextmanager
from typing import Any, Callable, Iterator

from src.observabilidad.privacidad import redactar_secretos

logger = logging.getLogger(__name__)
_APAGADO = {"0", "false", "no", "off"}


class _ObservacionNula:
    def update(self, **_: Any) -> None:
        pass


_NULA = _ObservacionNula()


class ObsNula:
    """Sin Langfuse: todas las operaciones son no-op."""

    activa = False

    @contextmanager
    def traza(self, nombre: str, sesion: str | None, **metadata: Any) -> Iterator[Any]:
        yield _NULA

    @contextmanager
    def observacion(self, nombre: str, tipo: str, **kw: Any) -> Iterator[Any]:
        yield _NULA

    def score(self, nombre: str, valor: float | str, sesion: str | None = None,
              tipo_dato: str | None = None) -> None:
        pass

    def flush(self) -> None:
        pass


def _enmascarar(*, data: Any, **_: Any) -> Any:
    """`mask` del SDK: redacta claves en cualquier string que llegue a exportarse."""
    if isinstance(data, str):
        return redactar_secretos(data)
    if isinstance(data, dict):
        return {k: _enmascarar(data=v) for k, v in data.items()}
    if isinstance(data, (list, tuple)):
        return [_enmascarar(data=v) for v in data]
    return data


class ObsLangfuse:
    """Envuelve un cliente Langfuse v5. `propagar` es `langfuse.propagate_attributes`."""

    activa = True

    def __init__(self, cliente: Any, propagar: Callable[..., Any]) -> None:
        self.cliente = cliente
        self._propagar = propagar

    @contextmanager
    def traza(self, nombre: str, sesion: str | None, **metadata: Any) -> Iterator[Any]:
        """Raíz de la traza (observación `agent`); la sesión agrupa las trazas del proyecto."""
        attrs = {"trace_name": nombre, "tags": ["despiece"]}
        if sesion:
            attrs["session_id"] = sesion
        with self._propagar(**attrs):
            with self._span(name=nombre, as_type="agent", metadata=metadata or None) as obs:
                yield obs

    @contextmanager
    def observacion(self, nombre: str, tipo: str, **kw: Any) -> Iterator[Any]:
        # Nunca input/output: si alguien los pasa por error, se descartan acá.
        kw.pop("input", None)
        kw.pop("output", None)
        with self._span(name=nombre, as_type=tipo, **kw) as obs:
            yield obs

    @contextmanager
    def _span(self, **kw: Any) -> Iterator[Any]:
        # Una excepción se marca sólo con su tipo y se relanza por fuera del span: así
        # OpenTelemetry no graba un evento con el mensaje, que puede traer contenido o claves.
        error: Exception | None = None
        with self.cliente.start_as_current_observation(**kw) as obs:
            try:
                yield obs
            except Exception as e:  # noqa: BLE001 - se relanza abajo
                obs.update(level="ERROR", status_message=type(e).__name__)
                error = e
        if error is not None:
            raise error

    def score(self, nombre: str, valor: float | str, sesion: str | None = None,
              tipo_dato: str | None = None) -> None:
        try:
            if sesion:
                self.cliente.create_score(name=nombre, value=valor, session_id=sesion,
                                          data_type=tipo_dato)
            else:
                self.cliente.score_current_trace(name=nombre, value=valor, data_type=tipo_dato)
        except Exception:  # noqa: BLE001 - la observabilidad nunca rompe el flujo
            logger.warning("No se pudo enviar el score %s a Langfuse", nombre)

    def flush(self) -> None:
        try:
            self.cliente.flush()
        except Exception:  # noqa: BLE001
            logger.warning("No se pudo vaciar la cola de Langfuse")


def langfuse_habilitado() -> bool:
    if os.getenv("LANGFUSE_ENABLED", "").strip().lower() in _APAGADO:
        return False
    return bool(os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"))


def crear_desde_env() -> ObsNula | ObsLangfuse:
    if not langfuse_habilitado():
        return ObsNula()
    try:
        from langfuse import Langfuse, is_langfuse_span, propagate_attributes
        # Lee LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY / LANGFUSE_BASE_URL del entorno.
        cliente = Langfuse(mask=_enmascarar, should_export_span=is_langfuse_span,
                           environment=os.getenv("LANGFUSE_ENVIRONMENT", "development"))
    except Exception:  # noqa: BLE001 - sin Langfuse la app funciona igual
        logger.warning("Langfuse configurado pero no se pudo iniciar; sigo sin observabilidad")
        return ObsNula()
    logger.info("Observabilidad con Langfuse activa")
    return ObsLangfuse(cliente, propagate_attributes)


_actual: ObsNula | ObsLangfuse | None = None


def obs() -> ObsNula | ObsLangfuse:
    """Instancia del proceso, creada la primera vez que se usa (como `get_client()`)."""
    global _actual
    if _actual is None:
        _actual = crear_desde_env()
    return _actual


def configurar(o: ObsNula | ObsLangfuse | None) -> None:
    """Fija la instancia (tests) o la resetea con None para volver a leer el entorno."""
    global _actual
    _actual = o

