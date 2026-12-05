"""Proyectos guardados entre sesiones (tabla `proyectos` en SQLite).

El estado de la conversación vive en el checkpointer (thread_id = id del proyecto); acá sólo
queda el índice: nombre, estado y un resumen serializable para listar y retomar.

La tabla `auditoria` es el registro durable de las decisiones humanas (HITL): qué despiece se
mostró, qué decidió la persona y qué planilla salió, con la huella sha256 de cada cosa. Es de sólo
inserción (los triggers rechazan UPDATE y DELETE) y guarda el run_id para cruzarla con las trazas.
Auditoría no es trazado: las trazas son para depurar y pueden rotarse; esto es la evidencia.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from src.observabilidad.trazas import run_id_actual

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS proyectos (
    id TEXT PRIMARY KEY,
    nombre TEXT NOT NULL,
    estado TEXT NOT NULL,
    resumen TEXT,
    creado TEXT NOT NULL,
    actualizado TEXT NOT NULL
)
"""
_ESQUEMA_AUDITORIA = """
CREATE TABLE IF NOT EXISTS auditoria (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    proyecto_id TEXT NOT NULL,
    ts TEXT NOT NULL,
    evento TEXT NOT NULL,
    run_id TEXT,
    datos TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS auditoria_proyecto ON auditoria (proyecto_id, id);
CREATE TRIGGER IF NOT EXISTS auditoria_sin_update BEFORE UPDATE ON auditoria
BEGIN SELECT RAISE(ABORT, 'auditoria es append-only'); END;
CREATE TRIGGER IF NOT EXISTS auditoria_sin_delete BEFORE DELETE ON auditoria
BEGIN SELECT RAISE(ABORT, 'auditoria es append-only'); END;
"""
_COLUMNAS = ("id", "nombre", "estado", "resumen", "creado", "actualizado")


def _ahora() -> str:
    return datetime.now(timezone.utc).isoformat()


class ProyectosRepo:
    def __init__(self, ruta_db: Path) -> None:
        self.ruta_db = Path(ruta_db)
        self.ruta_db.parent.mkdir(parents=True, exist_ok=True)
        with self._conectar() as con, con:
            con.execute(_ESQUEMA)
            con.executescript(_ESQUEMA_AUDITORIA)

    def _conectar(self) -> closing[sqlite3.Connection]:
        return closing(sqlite3.connect(self.ruta_db))

    @staticmethod
    def _fila(fila: tuple) -> dict:
        d = dict(zip(_COLUMNAS, fila))
        d["resumen"] = json.loads(d["resumen"]) if d["resumen"] is not None else None
        return d

    def crear(self, nombre: str) -> str:
        pid = uuid.uuid4().hex
        ahora = _ahora()
        with self._conectar() as con, con:
            con.execute("INSERT INTO proyectos VALUES (?, ?, ?, NULL, ?, ?)",
                        (pid, nombre, "conversando", ahora, ahora))
        return pid

    def actualizar(self, id: str, estado: str, resumen: dict | None) -> None:
        """Cambia el estado; con resumen None se conserva el último resumen guardado."""
        texto = json.dumps(resumen, ensure_ascii=False) if resumen is not None else None
        with self._conectar() as con, con:
            cur = con.execute(
                "UPDATE proyectos SET estado = ?, resumen = COALESCE(?, resumen), actualizado = ? "
                "WHERE id = ?",
                (estado, texto, _ahora(), id))
            if cur.rowcount == 0:
                raise KeyError(f"Proyecto inexistente: {id}")

    def obtener(self, id: str) -> dict | None:
        with self._conectar() as con:
            fila = con.execute(f"SELECT {', '.join(_COLUMNAS)} FROM proyectos WHERE id = ?",
                               (id,)).fetchone()
        return self._fila(fila) if fila else None

    def listar(self) -> list[dict]:
        with self._conectar() as con:
            filas = con.execute(f"SELECT {', '.join(_COLUMNAS)} FROM proyectos "
                                "ORDER BY actualizado DESC, creado DESC").fetchall()
        return [self._fila(f) for f in filas]

    def registrar_auditoria(self, proyecto_id: str, evento: str, **datos) -> None:
        with self._conectar() as con, con:
            con.execute(
                "INSERT INTO auditoria (proyecto_id, ts, evento, run_id, datos) "
                "VALUES (?, ?, ?, ?, ?)",
                (proyecto_id, _ahora(), evento, run_id_actual(),
                 json.dumps(datos, ensure_ascii=False, sort_keys=True)))

    def auditoria(self, proyecto_id: str) -> list[dict]:
        with self._conectar() as con:
            filas = con.execute("SELECT ts, evento, run_id, datos FROM auditoria "
                                "WHERE proyecto_id = ? ORDER BY id", (proyecto_id,)).fetchall()
        return [{"ts": ts, "evento": ev, "run_id": rid, "datos": json.loads(d)}
                for ts, ev, rid, d in filas]
