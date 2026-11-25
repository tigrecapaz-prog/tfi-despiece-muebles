from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from app.api import app, get_servicio
from src.agents.acciones import AccionAgente
from src.agents.grafo import construir_grafo
from src.agents.llm import FakeLLM
from src.agents.servicio import ServicioDiseno
from src.catalogo.repositorio import CatalogoLocal
from src.memory.proyectos import ProyectosRepo
from src.tools.catalogo_mcp import CatalogoLocalAsync
from src.tools.registro import crear_registro

ESPEC = dict(tipo="bajo_mesada", ancho_total=800, alto_total=900, profundidad=600,
             material_cuerpo="180TXTMDF18", material_frentes="180TXTMDF18",
             modulos=[dict(ancho=800, frente="puertas", n_puertas=2, estante=True,
                           bisagra="BIS-35-SUP")])
MSG_409 = "El proyecto espera tu aprobación: aprobá, modificá o rechazá el despiece."


def guion():
    return [AccionAgente(accion="preguntar", mensaje="¿Qué mueble querés armar?"),
            AccionAgente(accion="usar_tool", tool="seleccionar_mueble",
                         args=dict(tipo="bajo_mesada")),
            AccionAgente(accion="usar_tool", tool="calcular_despiece", args=dict(espec=ESPEC)),
            AccionAgente(accion="proponer_revision", mensaje="¿Te parece bien así?")]


@pytest.fixture
def client(tmp_path):
    reg = crear_registro(CatalogoLocalAsync(CatalogoLocal(Path("data/catalogo"))))
    grafo = construir_grafo(FakeLLM(guion()), reg, InMemorySaver())
    servicio = ServicioDiseno(grafo, ProyectosRepo(tmp_path / "app.sqlite"))
    app.dependency_overrides[get_servicio] = lambda: servicio
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def hasta_aprobacion(client):
    r = client.post("/api/chat", json={"mensaje": "Hola"})
    assert r.status_code == 200
    pid = r.json()["proyecto_id"]
    r = client.post("/api/chat", json={"proyecto_id": pid, "mensaje": "bajo mesada de 80"})
    assert r.status_code == 200
    return pid, r.json()


def test_chat_crea_proyecto(client):
    r = client.post("/api/chat", json={"mensaje": "Hola"})
    d = r.json()
    assert r.status_code == 200 and d["estado"] == "conversando"
    assert d["respuesta"] == "¿Qué mueble querés armar?" and d["resumen"] is None
    assert client.get(f"/api/proyectos/{d['proyecto_id']}").json()["estado"] == "conversando"
    assert [p["id"] for p in client.get("/api/proyectos").json()] == [d["proyecto_id"]]


def test_flujo_aprobacion_y_planilla(client):
    pid, d = hasta_aprobacion(client)
    assert d["estado"] == "esperando_aprobacion" and d["resumen"]["piezas"]
    assert client.get(f"/api/proyectos/{pid}").json()["resumen"] == d["resumen"]
    assert client.get(f"/api/proyectos/{pid}/planilla.csv").status_code == 404
    r = client.post("/api/chat", json={"proyecto_id": pid, "mensaje": "otra cosa"})
    assert r.status_code == 409 and r.json()["detail"] == MSG_409
    r = client.post(f"/api/proyectos/{pid}/aprobacion", json={"decision": "aprobar"})
    assert r.status_code == 200 and r.json()["estado"] == "finalizado"
    csv = client.get(f"/api/proyectos/{pid}/planilla.csv")
    assert csv.status_code == 200
    assert csv.headers["content-type"] == "text/csv; charset=utf-8"
    assert csv.headers["content-disposition"] == f'attachment; filename="planilla-{pid}.csv"'
    assert csv.content.startswith(b"\xef\xbb\xbf")
    assert client.get(f"/api/proyectos/{pid}").json()["estado"] == "finalizado"


def test_aprobar_dos_veces_409(client):
    pid, _ = hasta_aprobacion(client)
    assert client.post(f"/api/proyectos/{pid}/aprobacion",
                       json={"decision": "aprobar"}).status_code == 200
    r = client.post(f"/api/proyectos/{pid}/aprobacion", json={"decision": "aprobar"})
    assert r.status_code == 409


def test_rechazar_descarta(client):
    pid, _ = hasta_aprobacion(client)
    r = client.post(f"/api/proyectos/{pid}/aprobacion", json={"decision": "rechazar"})
    assert r.json()["estado"] == "descartado"


def test_inexistente_404(client):
    assert client.get("/api/proyectos/nope").status_code == 404
    assert client.get("/api/proyectos/nope/planilla.csv").status_code == 404
    assert client.post("/api/proyectos/nope/aprobacion",
                       json={"decision": "aprobar"}).status_code == 404
    assert client.post("/api/chat",
                       json={"proyecto_id": "nope", "mensaje": "hola"}).status_code == 404


def test_decision_invalida_422(client):
    pid, _ = hasta_aprobacion(client)
    r = client.post(f"/api/proyectos/{pid}/aprobacion", json={"decision": "quizás"})
    assert r.status_code == 422
