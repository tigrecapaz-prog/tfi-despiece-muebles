from pathlib import Path

import httpx
import pytest
from streamlit.testing.v1 import AppTest

from app import cliente_api

UI = Path(__file__).resolve().parents[2] / "app" / "ui.py"
RESUMEN = {"piezas": [{"designacion": "Lateral", "cantidad": 2,
                       "medidas": "720 × 560 × 18 mm", "material": "Blanco"}],
           "herrajes": [{"nombre": "Bisagra", "cantidad": 4}],
           "advertencias": ["Estante de 950 mm sin refuerzo"], "placas": ["Blanco"]}


LISTAR_REAL = cliente_api.listar_proyectos


@pytest.fixture(autouse=True)
def sin_proyectos_guardados(monkeypatch):
    monkeypatch.setattr(cliente_api, "listar_proyectos", lambda: [])


def resp(estado="conversando", resumen=None, texto="Hola, ¿qué mueble?"):
    return {"proyecto_id": "p1", "respuesta": texto, "estado": estado, "resumen": resumen}


def app():
    at = AppTest.from_file(str(UI), default_timeout=30)
    return at.run()


def etiquetas(at):
    return [b.label for b in at.button]


def test_titulo_y_chat():
    at = app()
    assert at.title[0].value == "Diseñá tu mueble"
    assert len(at.chat_input) == 1 and not at.exception


def test_mensaje_muestra_respuesta(monkeypatch):
    monkeypatch.setattr(cliente_api, "enviar_mensaje", lambda pid, m: resp())
    at = app()
    at.chat_input[0].set_value("hola").run()
    assert not at.exception
    assert any("¿qué mueble?" in c.value for c in at.chat_message[-1].markdown)


def test_esperando_aprobacion_botones_y_sin_chat(monkeypatch):
    monkeypatch.setattr(cliente_api, "enviar_mensaje",
                        lambda pid, m: resp("esperando_aprobacion", RESUMEN))
    at = app()
    at.chat_input[0].set_value("bajo mesada").run()
    assert {"Aprobar", "Modificar", "Rechazar"} <= set(etiquetas(at))
    assert len(at.chat_input) == 0
    assert any("950" in w.value for w in at.warning)


def test_modificar_exige_comentario(monkeypatch):
    llamadas = []
    monkeypatch.setattr(cliente_api, "enviar_mensaje",
                        lambda pid, m: resp("esperando_aprobacion", RESUMEN))
    monkeypatch.setattr(cliente_api, "enviar_decision",
                        lambda *a: llamadas.append(a) or resp())
    at = app()
    at.chat_input[0].set_value("x").run()
    [b for b in at.button if b.label == "Modificar"][0].click().run()
    assert len(at.error) == 1 and not llamadas


def test_aprobar_finaliza(monkeypatch):
    monkeypatch.setattr(cliente_api, "enviar_mensaje",
                        lambda pid, m: resp("esperando_aprobacion", RESUMEN))
    monkeypatch.setattr(cliente_api, "enviar_decision",
                        lambda pid, d, c: resp("finalizado", None, "Listo"))
    monkeypatch.setattr(cliente_api, "descargar_planilla", lambda pid: b"a;b")
    at = app()
    at.chat_input[0].set_value("x").run()
    [b for b in at.button if b.label == "Aprobar"][0].click().run()
    assert not at.exception and at.session_state["estado"] == "finalizado"
    assert at.session_state["planilla"] == b"a;b"
    assert len(at.chat_input) == 0


def test_error_api_muestra_st_error(monkeypatch):
    def falla(pid, m):
        raise cliente_api.ErrorAPI("El servicio del agente no está disponible")
    monkeypatch.setattr(cliente_api, "enviar_mensaje", falla)
    at = app()
    at.chat_input[0].set_value("hola").run()
    assert at.error[0].value == "El servicio del agente no está disponible"
    assert not at.exception


def test_nuevo_proyecto_reinicia(monkeypatch):
    monkeypatch.setattr(cliente_api, "enviar_mensaje", lambda pid, m: resp())
    at = app()
    at.chat_input[0].set_value("hola").run()
    [b for b in at.button if b.label == "Nuevo proyecto"][0].click().run()
    assert at.session_state["proyecto_id"] is None and at.session_state["mensajes"] == []


# --- cliente_api con httpx.MockTransport ---

def transporte(handler):
    return httpx.MockTransport(handler)


def test_enviar_mensaje_ok():
    def h(req):
        assert req.url.path == "/api/chat"
        return httpx.Response(200, json=resp())
    r = cliente_api.enviar_mensaje(None, "hola", "http://x", transporte(h))
    assert r["proyecto_id"] == "p1"


def test_enviar_decision_y_planilla():
    def h(req):
        if req.url.path.endswith("/aprobacion"):
            return httpx.Response(200, json=resp("finalizado"))
        return httpx.Response(200, content=b"\xef\xbb\xbfcsv")
    t = transporte(h)
    assert cliente_api.enviar_decision("p1", "aprobar", "", "http://x", t)["estado"] == "finalizado"
    assert cliente_api.descargar_planilla("p1", "http://x", t) == b"\xef\xbb\xbfcsv"


def test_error_409_usa_detail():
    t = transporte(lambda r: httpx.Response(409, json={"detail": "El proyecto espera tu aprobación"}))
    with pytest.raises(cliente_api.ErrorAPI, match="espera tu aprobación"):
        cliente_api.enviar_mensaje("p1", "x", "http://x", t)


def test_error_sin_detail():
    t = transporte(lambda r: httpx.Response(500, text="boom"))
    with pytest.raises(cliente_api.ErrorAPI, match="500"):
        cliente_api.enviar_mensaje("p1", "x", "http://x", t)


def test_conexion_rechazada():
    def h(req):
        raise httpx.ConnectError("refused")
    with pytest.raises(cliente_api.ErrorAPI, match=r"No me pude conectar.*API_URL=http://x"):
        cliente_api.enviar_mensaje("p1", "x", "http://x", transporte(h))


def test_cliente_obtener_planos():
    t = transporte(lambda r: httpx.Response(200, json={"planos": ["<svg/>"],
                                                        "placas_por_material": {"A": 1}}))
    assert cliente_api.obtener_planos("p1", "http://x", t)["planos"] == ["<svg/>"]


def test_finalizado_muestra_descarga_y_planos(monkeypatch):
    monkeypatch.setattr(cliente_api, "enviar_mensaje",
                        lambda pid, m: resp("esperando_aprobacion", RESUMEN))
    monkeypatch.setattr(cliente_api, "enviar_decision",
                        lambda pid, d, c: resp("finalizado", None, "Listo"))
    monkeypatch.setattr(cliente_api, "descargar_planilla", lambda pid: b"a;b")
    monkeypatch.setattr(cliente_api, "obtener_planos",
                        lambda pid: {"planos": ["<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 1 1\"></svg>"], "placas_por_material": {"Blanco": 1}})
    at = app()
    at.chat_input[0].set_value("x").run()
    [b for b in at.button if b.label == "Aprobar"][0].click().run()
    assert not at.exception
    assert [e.label for e in at.expander] == ["Planos de corte"]
    assert any("Blanco" in m.value for m in at.expander[0].markdown)


# --- retomar proyectos guardados ---

GUARDADOS = [{"id": "p9", "nombre": "cocina depto", "estado": "esperando_aprobacion",
              "resumen": RESUMEN, "creado": "x", "actualizado": "x"},
             {"id": "p8", "nombre": "placard", "estado": "finalizado", "resumen": None,
              "creado": "x", "actualizado": "x"}]


def test_mis_proyectos_retoma_uno_esperando_aprobacion(monkeypatch):
    monkeypatch.setattr(cliente_api, "listar_proyectos", lambda: GUARDADOS)
    monkeypatch.setattr(cliente_api, "obtener_proyecto", lambda pid: {
        **GUARDADOS[0], "mensajes": [{"rol": "usuario", "contenido": "quiero un bajo mesada"},
                                     {"rol": "asistente", "contenido": "¿Te parece bien así?"}]})
    at = app()
    assert at.sidebar.selectbox[0].label == "Mis proyectos"
    at.sidebar.selectbox[0].select("p9").run()
    [b for b in at.button if b.label == "Abrir proyecto"][0].click().run()
    assert not at.exception
    ss = at.session_state
    assert ss["proyecto_id"] == "p9" and ss["estado"] == "esperando_aprobacion"
    assert ss["resumen"] == RESUMEN and len(ss["mensajes"]) == 2
    assert {"Aprobar", "Modificar", "Rechazar"} <= set(etiquetas(at))
    assert any("bajo mesada" in m.value for c in at.chat_message for m in c.markdown)


def test_mis_proyectos_retoma_uno_finalizado_con_planilla(monkeypatch):
    monkeypatch.setattr(cliente_api, "listar_proyectos", lambda: GUARDADOS)
    monkeypatch.setattr(cliente_api, "obtener_proyecto", lambda pid: {
        **GUARDADOS[1], "resumen": RESUMEN, "mensajes": [{"rol": "asistente", "contenido": "Listo"}]})
    monkeypatch.setattr(cliente_api, "descargar_planilla", lambda pid: b"a;b")
    monkeypatch.setattr(cliente_api, "obtener_planos", lambda pid: {"planos": [], "placas_por_material": {}})
    at = app()
    at.sidebar.selectbox[0].select("p8").run()
    [b for b in at.button if b.label == "Abrir proyecto"][0].click().run()
    assert not at.exception and at.session_state["estado"] == "finalizado"
    assert at.session_state["planilla"] == b"a;b"


def test_mis_proyectos_sin_api_no_rompe(monkeypatch):
    def falla():
        raise cliente_api.ErrorAPI("sin conexión")
    monkeypatch.setattr(cliente_api, "listar_proyectos", falla)
    at = app()
    assert not at.exception and len(at.error) == 0


def test_cliente_listar_y_obtener_proyecto():
    def h(req):
        if req.url.path == "/api/proyectos":
            return httpx.Response(200, json=GUARDADOS)
        assert req.url.path == "/api/proyectos/p9"
        return httpx.Response(200, json={**GUARDADOS[0], "mensajes": []})
    t = transporte(h)
    assert [p["id"] for p in LISTAR_REAL("http://x", t)] == ["p9", "p8"]
    assert cliente_api.obtener_proyecto("p9", "http://x", t)["mensajes"] == []


# --- F: herrajes, comentario, mensajes no enviados, timeout

def test_finalizado_ofrece_planilla_y_herrajes(monkeypatch):
    monkeypatch.setattr(cliente_api, "enviar_mensaje",
                        lambda pid, m: resp("esperando_aprobacion", RESUMEN))
    monkeypatch.setattr(cliente_api, "enviar_decision",
                        lambda pid, d, c: resp("finalizado", None, "Listo"))
    monkeypatch.setattr(cliente_api, "descargar_planilla", lambda pid: b"a;b")
    monkeypatch.setattr(cliente_api, "descargar_herrajes", lambda pid: b"h;1")
    monkeypatch.setattr(cliente_api, "obtener_planos",
                        lambda pid: {"planos": [], "placas_por_material": {}})
    at = app()
    at.chat_input[0].set_value("x").run()
    [b for b in at.button if b.label == "Aprobar"][0].click().run()
    assert not at.exception and at.session_state["herrajes"] == b"h;1"
    etiquetas_descarga = [d.proto.label for d in at.get("download_button")]
    assert "Descargar lista de herrajes (CSV)" in etiquetas_descarga


def test_decidir_limpia_el_comentario(monkeypatch):
    monkeypatch.setattr(cliente_api, "enviar_mensaje",
                        lambda pid, m: resp("esperando_aprobacion", RESUMEN))
    monkeypatch.setattr(cliente_api, "enviar_decision",
                        lambda pid, d, c: resp("esperando_aprobacion", RESUMEN, "Así queda"))
    at = app()
    at.chat_input[0].set_value("x").run()
    at.text_area[0].input("tres estantes").run()
    [b for b in at.button if b.label == "Modificar"][0].click().run()
    assert not at.exception
    assert at.text_area[0].value == ""


def test_mensaje_que_fallo_queda_marcado_no_enviado(monkeypatch):
    def falla(pid, m):
        raise cliente_api.ErrorAPI("El servicio del agente no está disponible")
    monkeypatch.setattr(cliente_api, "enviar_mensaje", falla)
    at = app()
    at.chat_input[0].set_value("hola").run()
    assert at.session_state["mensajes"][-1] == {"rol": "usuario", "contenido": "hola",
                                                "no_enviado": True}
    assert any("No enviado" in c.value for c in at.caption)


def test_timeout_del_chat_alcanza_para_turnos_largos():
    assert cliente_api.TIMEOUT_CHAT >= 180


def test_cliente_descargar_herrajes():
    def h(req):
        assert req.url.path == "/api/proyectos/p1/herrajes.csv"
        return httpx.Response(200, content=b"\xef\xbb\xbfh")
    assert cliente_api.descargar_herrajes("p1", "http://x", transporte(h)) == b"\xef\xbb\xbfh"
