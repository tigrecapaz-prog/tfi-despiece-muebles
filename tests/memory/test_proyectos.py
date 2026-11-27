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
