"""Proyectos guardados entre sesiones (tabla `proyectos` en SQLite).

El estado de la conversación vive en el checkpointer (thread_id = id del proyecto); acá sólo
queda el índice: nombre, estado y un resumen serializable para listar y retomar.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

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
_COLUMNAS = ("id", "nombre", "estado", "resumen", "creado", "actualizado")


def _ahora() -> str:
    return datetime.now(timezone.utc).isoformat()


class ProyectosRepo:
    def __init__(self, ruta_db: Path) -> None:
        self.ruta_db = Path(ruta_db)
        self.ruta_db.parent.mkdir(parents=True, exist_ok=True)
        with self._conectar() as con, con:
            con.execute(_ESQUEMA)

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
