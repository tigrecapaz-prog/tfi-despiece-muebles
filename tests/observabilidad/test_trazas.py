import json
from datetime import datetime, timezone

from src.observabilidad.trazas import Trazador, nuevo_run_id, usar_run_id


def test_registrar_escribe_linea_json(tmp_path):
    t = Trazador(tmp_path)
    t.registrar("tool", nombre="x", ms=3)
    hoy = datetime.now(timezone.utc).date()
    archivo = tmp_path / f"{hoy.isoformat()}.jsonl"
    lineas = archivo.read_text(encoding="utf-8").splitlines()
    assert len(lineas) == 1
    obj = json.loads(lineas[0])
    assert obj["evento"] == "tool" and obj["nombre"] == "x" and obj["ms"] == 3
    assert "ts" in obj and "run_id" in obj
    assert datetime.fromisoformat(obj["ts"]).utcoffset().total_seconds() == 0


def test_utf8_sin_escapar(tmp_path):
    t = Trazador(tmp_path)
    t.registrar("msg", texto="melamina blanca ñandú")
    raw = next(tmp_path.glob("*.jsonl")).read_text(encoding="utf-8")
    assert "ñandú" in raw


def test_run_id_contextvar(tmp_path):
    t = Trazador(tmp_path)
    rid = nuevo_run_id()
    assert isinstance(rid, str) and rid
    t.registrar("a")
    with usar_run_id("run-xyz"):
        t.registrar("b")
    t.registrar("c")
    hoy = datetime.now(timezone.utc).date()
    ev = {e["evento"]: e["run_id"] for e in t.leer(hoy)}
    assert ev == {"a": rid, "b": "run-xyz", "c": rid}


def test_leer_fecha_sin_archivo(tmp_path):
    from datetime import date
    assert Trazador(tmp_path).leer(date(2000, 1, 1)) == []
