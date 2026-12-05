"""Trazas JSONL: un objeto JSON por linea, un archivo por fecha UTC."""
from __future__ import annotations

import json
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Iterator

from src.observabilidad.privacidad import redactar_secretos

_run_id: ContextVar[str | None] = ContextVar("run_id", default=None)


def nuevo_run_id() -> str:
    """Genera un run_id, lo deja activo en el contexto actual y lo devuelve."""
    rid = uuid.uuid4().hex
    _run_id.set(rid)
    return rid


def run_id_actual() -> str | None:
    return _run_id.get()


@contextmanager
def usar_run_id(run_id: str) -> Iterator[str]:
    token = _run_id.set(run_id)
    try:
        yield run_id
    finally:
        _run_id.reset(token)


class Trazador:
    def __init__(self, directorio: Path) -> None:
        self.directorio = Path(directorio)

    def _archivo(self, fecha: date) -> Path:
        return self.directorio / f"{fecha.isoformat()}.jsonl"

    def registrar(self, evento: str, **datos) -> None:
        ahora = datetime.now(timezone.utc)
        linea = {"ts": ahora.isoformat(), "run_id": _run_id.get(), "evento": evento, **datos}
        self.directorio.mkdir(parents=True, exist_ok=True)
        with self._archivo(ahora.date()).open("a", encoding="utf-8") as f:
            f.write(redactar_secretos(json.dumps(linea, ensure_ascii=False, default=str)) + "\n")

    def leer(self, fecha: date) -> list[dict]:
        archivo = self._archivo(fecha)
        if not archivo.exists():
            return []
        with archivo.open(encoding="utf-8") as f:
            return [json.loads(l) for l in f if l.strip()]
