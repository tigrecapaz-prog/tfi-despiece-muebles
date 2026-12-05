import pytest

from src.memory.proyectos import ProyectosRepo


def test_crear_obtener_actualizar_listar(tmp_path):
    repo = ProyectosRepo(tmp_path / "proyectos.sqlite")
    pid = repo.crear("cocina depto")
    assert isinstance(pid, str) and len(pid) == 32

    p = repo.obtener(pid)
    assert p["id"] == pid and p["nombre"] == "cocina depto"
    assert p["estado"] == "conversando" and p["resumen"] is None

    repo.actualizar(pid, "finalizado", {"placas": 2, "piezas": [{"designacion": "puerta"}]})
    p = repo.obtener(pid)
    assert p["estado"] == "finalizado"
    assert p["resumen"] == {"placas": 2, "piezas": [{"designacion": "puerta"}]}

    otro = repo.crear("placard dormitorio")
    ids = [x["id"] for x in repo.listar()]
    assert set(ids) == {pid, otro} and len(ids) == 2


def test_inexistente(tmp_path):
    repo = ProyectosRepo(tmp_path / "sub" / "p.sqlite")
    assert repo.obtener("nada") is None
    assert repo.listar() == []
    with pytest.raises(KeyError):
        repo.actualizar("nada", "finalizado", None)


def test_persiste_entre_instancias(tmp_path):
    ruta = tmp_path / "p.sqlite"
    pid = ProyectosRepo(ruta).crear("vanitory baño")
    assert ProyectosRepo(ruta).obtener(pid)["nombre"] == "vanitory baño"


def test_actualizar_sin_resumen_conserva_el_anterior(tmp_path):
    repo = ProyectosRepo(tmp_path / "p.sqlite")
    pid = repo.crear("cocina")
    repo.actualizar(pid, "esperando_aprobacion", {"piezas": [1]})
    repo.actualizar(pid, "conversando", None)
    p = repo.obtener(pid)
    assert p["estado"] == "conversando" and p["resumen"] == {"piezas": [1]}
    repo.actualizar(pid, "esperando_aprobacion", {"piezas": [2]})
    assert repo.obtener(pid)["resumen"] == {"piezas": [2]}


def test_auditoria_registra_en_orden_con_run_id(tmp_path):
    from src.observabilidad.trazas import usar_run_id
    repo = ProyectosRepo(tmp_path / "p.sqlite")
    pid = repo.crear("vanitory")
    otro = repo.crear("otro")
    with usar_run_id("r1"):
        repo.registrar_auditoria(pid, "revision_solicitada", despiece_sha256="abc")
    repo.registrar_auditoria(pid, "decision", decision="aprobar", comentario="",
                             despiece_sha256="abc")
    repo.registrar_auditoria(otro, "decision", decision="rechazar")
    eventos = repo.auditoria(pid)
    assert [e["evento"] for e in eventos] == ["revision_solicitada", "decision"]
    assert eventos[0]["run_id"] == "r1" and eventos[1]["run_id"] is None
    assert eventos[1]["datos"] == {"decision": "aprobar", "comentario": "",
                                   "despiece_sha256": "abc"}
    assert eventos[0]["ts"] <= eventos[1]["ts"]
    assert repo.auditoria("nada") == []


def test_auditoria_es_solo_insercion(tmp_path):
    import sqlite3
    repo = ProyectosRepo(tmp_path / "p.sqlite")
    pid = repo.crear("x")
    repo.registrar_auditoria(pid, "decision", decision="aprobar")
    with sqlite3.connect(repo.ruta_db) as con:
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            con.execute("UPDATE auditoria SET evento = 'otro'")
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            con.execute("DELETE FROM auditoria")
    assert len(repo.auditoria(pid)) == 1
