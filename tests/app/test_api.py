import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

import app.api as api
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


def test_chat_en_proyecto_cerrado_409(client):
    pid, _ = hasta_aprobacion(client)
    client.post(f"/api/proyectos/{pid}/aprobacion", json={"decision": "aprobar"})
    r = client.post("/api/chat", json={"proyecto_id": pid, "mensaje": "hola"})
    assert r.status_code == 409
    assert r.json()["detail"] == "El proyecto ya está cerrado; empezá uno nuevo."


def test_respuesta_solo_del_turno_actual(client):
    pid, d = hasta_aprobacion(client)
    assert d["respuesta"] == "¿Te parece bien así?"
    r = client.post(f"/api/proyectos/{pid}/aprobacion", json={"decision": "rechazar"})
    assert r.json()["respuesta"] == "Listo, descarté este diseño."


class _Roto(ServicioDiseno):
    async def chatear(self, proyecto_id, mensaje):
        raise RuntimeError("boom")


def test_error_inesperado_500_en_espanol(tmp_path, caplog):
    servicio = _Roto(None, ProyectosRepo(tmp_path / "a.sqlite"))
    app.dependency_overrides[get_servicio] = lambda: servicio
    try:
        with TestClient(app) as c:
            r = c.post("/api/chat", json={"mensaje": "hola"})
            assert r.status_code == 500
            assert r.json()["detail"] == "Ocurrió un error interno; intentá de nuevo."
            assert c.get("/api/proyectos").status_code == 200
    finally:
        app.dependency_overrides.clear()
    assert "boom" in caplog.text


# --- cableado real (_construir_servicio / lifespan) con dependencias falsas
@pytest.fixture
def cableado(tmp_path, monkeypatch):
    eventos = {"saver": 0, "cerrado": 0}

    class Saver:
        @staticmethod
        @asynccontextmanager
        async def from_conn_string(ruta):
            eventos["saver"] += 1
            await asyncio.sleep(0.05)
            try:
                yield InMemorySaver()
            finally:
                eventos["cerrado"] += 1

    monkeypatch.setenv("DB_PATH", str(tmp_path / "x.sqlite"))
    monkeypatch.setenv("TRACES_DIR", str(tmp_path / "tr"))
    monkeypatch.setattr(api, "AsyncSqliteSaver", Saver)
    monkeypatch.setattr(api, "CatalogoMCP",
                        lambda url: CatalogoLocalAsync(CatalogoLocal(Path("data/catalogo"))))
    monkeypatch.setattr(api, "crear_llm_desde_env", lambda trazador=None: FakeLLM(guion()))
    return eventos


async def test_primeras_peticiones_concurrentes_construyen_una_vez(cableado):
    async with api.lifespan(app):
        req = SimpleNamespace(app=app)
        a, b = await asyncio.gather(api.get_servicio(req), api.get_servicio(req))
        assert a is b and cableado["saver"] == 1
        assert cableado["cerrado"] == 0
    assert cableado["cerrado"] == 1


async def test_fallo_de_construccion_es_503_y_no_abre_el_saver(cableado, monkeypatch):
    def sin_clave(trazador=None):
        raise RuntimeError("falta la clave")
    monkeypatch.setattr(api, "crear_llm_desde_env", sin_clave)
    async with api.lifespan(app):
        with pytest.raises(HTTPException) as e:
            await api.get_servicio(SimpleNamespace(app=app))
        assert e.value.status_code == 503
        assert e.value.detail == "El servicio del agente no está disponible"
    assert cableado["saver"] == 0


def test_planos(client):
    pid, _ = hasta_aprobacion(client)
    assert client.get(f"/api/proyectos/{pid}/planos").status_code == 404
    client.post(f"/api/proyectos/{pid}/aprobacion", json={"decision": "aprobar"})
    r = client.get(f"/api/proyectos/{pid}/planos")
    assert r.status_code == 200
    d = r.json()
    assert d["placas_por_material"]
    assert len(d["planos"]) == sum(d["placas_por_material"].values())
    assert all(x.startswith("<svg") for x in d["planos"])
    assert client.get("/api/proyectos/nope/planos").status_code == 404


def test_obtener_proyecto_devuelve_la_conversacion_para_retomar(client):
    pid, d = hasta_aprobacion(client)
    p = client.get(f"/api/proyectos/{pid}").json()
    assert p["estado"] == "esperando_aprobacion" and p["resumen"] == d["resumen"]
    assert p["mensajes"] == [
        {"rol": "usuario", "contenido": "Hola"},
        {"rol": "asistente", "contenido": "¿Qué mueble querés armar?"},
        {"rol": "usuario", "contenido": "bajo mesada de 80"},
        {"rol": "asistente", "contenido": "¿Te parece bien así?"}]
    client.post(f"/api/proyectos/{pid}/aprobacion", json={"decision": "aprobar"})
    p = client.get(f"/api/proyectos/{pid}").json()
    assert p["estado"] == "finalizado" and p["resumen"] == d["resumen"]
    assert p["mensajes"][-1]["rol"] == "asistente" and "Listo" in p["mensajes"][-1]["contenido"]
    assert all(m["rol"] in ("usuario", "asistente") for m in p["mensajes"])


def test_herrajes_csv(client):
    pid, _ = hasta_aprobacion(client)
    assert client.get(f"/api/proyectos/{pid}/herrajes.csv").status_code == 404
    client.post(f"/api/proyectos/{pid}/aprobacion", json={"decision": "aprobar"})
    r = client.get(f"/api/proyectos/{pid}/herrajes.csv")
    assert r.status_code == 200 and r.headers["content-type"] == "text/csv; charset=utf-8"
    assert r.headers["content-disposition"] == f'attachment; filename="herrajes-{pid}.csv"'
    assert r.content.startswith(b"\xef\xbb\xbf") and b"BIS-35-SUP" in r.content
    assert client.get("/api/proyectos/nope/herrajes.csv").status_code == 404


def test_planos_salen_de_los_svg_guardados(client):
    pid, _ = hasta_aprobacion(client)
    client.post(f"/api/proyectos/{pid}/aprobacion", json={"decision": "aprobar"})
    servicio = app.dependency_overrides[get_servicio]()
    cfg = {"configurable": {"thread_id": pid}}
    asyncio.run(servicio.grafo.aupdate_state(cfg, {"planos_svg": ["<svg>guardado</svg>"]}))
    assert client.get(f"/api/proyectos/{pid}/planos").json()["planos"] == ["<svg>guardado</svg>"]


# --- respuesta vacía del asistente
class _GrafoMudo:
    """Grafo que no agrega mensajes del asistente."""

    def __init__(self, estado):
        self.valores = {"estado": estado, "mensajes": []}

    async def aget_state(self, cfg):
        return SimpleNamespace(values=self.valores)

    async def ainvoke(self, entrada, cfg):
        return {}


async def test_turno_sin_respuesta_usa_un_mensaje_por_estado(tmp_path):
    repo = ProyectosRepo(tmp_path / "m.sqlite")
    pid = repo.crear("x")
    repo.actualizar(pid, "esperando_aprobacion", None)
    r = await ServicioDiseno(_GrafoMudo("conversando"), repo).decidir(pid, "modificar", "otra cosa")
    assert r.respuesta == "Dale, contame qué querés cambiar."
    r = await ServicioDiseno(_GrafoMudo("esperando_aprobacion"), repo).chatear(None, "hola")
    assert r.respuesta == "Revisá el despiece y aprobalo, modificalo o rechazalo."


def test_proponer_revision_sin_mensaje_responde_igual(tmp_path):
    reg = crear_registro(CatalogoLocalAsync(CatalogoLocal(Path("data/catalogo"))))
    guion_mudo = guion()[:3] + [AccionAgente(accion="proponer_revision")]
    servicio = ServicioDiseno(construir_grafo(FakeLLM(guion_mudo), reg, InMemorySaver()),
                              ProyectosRepo(tmp_path / "a.sqlite"))
    app.dependency_overrides[get_servicio] = lambda: servicio
    try:
        with TestClient(app) as c:
            pid = c.post("/api/chat", json={"mensaje": "Hola"}).json()["proyecto_id"]
            d = c.post("/api/chat", json={"proyecto_id": pid, "mensaje": "dale"}).json()
    finally:
        app.dependency_overrides.clear()
    assert d["estado"] == "esperando_aprobacion"
    assert d["respuesta"] == "Revisá el despiece y aprobalo, modificalo o rechazalo."


def _auditoria(client, pid):
    r = client.get(f"/api/proyectos/{pid}/auditoria")
    assert r.status_code == 200
    return r.json()


def test_auditoria_de_un_despiece_aprobado(client):
    pid, _ = hasta_aprobacion(client)
    client.post(f"/api/proyectos/{pid}/aprobacion",
                json={"decision": "aprobar", "comentario": "ok"})
    eventos = _auditoria(client, pid)
    assert [e["evento"] for e in eventos] == ["revision_solicitada", "decision",
                                             "planilla_generada"]
    revision, decision, planilla = (e["datos"] for e in eventos)
    assert decision["decision"] == "aprobar" and decision["comentario"] == "ok"
    # La planilla sale exactamente del despiece que se mostró y se aprobó.
    huella = revision["despiece_sha256"]
    assert len(huella) == 64
    assert decision["despiece_sha256"] == huella == planilla["despiece_sha256"]
    import hashlib
    csv = client.get(f"/api/proyectos/{pid}/planilla.csv").content[3:]  # sin BOM
    assert planilla["planilla_sha256"] == hashlib.sha256(csv).hexdigest()


def test_despiece_rechazado_nunca_genera_planilla(client):
    pid, _ = hasta_aprobacion(client)
    client.post(f"/api/proyectos/{pid}/aprobacion", json={"decision": "rechazar"})
    assert client.get(f"/api/proyectos/{pid}/planilla.csv").status_code == 404
    assert client.get(f"/api/proyectos/{pid}/herrajes.csv").status_code == 404
    assert client.get(f"/api/proyectos/{pid}/planos").status_code == 404
    eventos = _auditoria(client, pid)
    assert [e["evento"] for e in eventos] == ["revision_solicitada", "decision"]
    assert eventos[1]["datos"]["decision"] == "rechazar"


def test_modificar_queda_auditado_sin_planilla(client):
    pid, _ = hasta_aprobacion(client)
    client.post(f"/api/proyectos/{pid}/aprobacion",
                json={"decision": "modificar", "comentario": "más alto"})
    eventos = _auditoria(client, pid)
    assert [e["evento"] for e in eventos] == ["revision_solicitada", "decision"]
    assert eventos[1]["datos"]["comentario"] == "más alto"


def test_auditoria_inexistente_404(client):
    assert client.get("/api/proyectos/nope/auditoria").status_code == 404
