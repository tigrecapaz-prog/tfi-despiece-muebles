"""Langfuse opcional: apagado por defecto, sólo metadatos, y nunca rompe el flujo."""
import json
from collections import deque
from contextlib import contextmanager
from pathlib import Path

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from src.agents.grafo import construir_grafo
from src.agents.llm import GeminiLLM
from src.agents.servicio import ServicioDiseno
from src.catalogo.repositorio import CatalogoLocal
from src.memory.proyectos import ProyectosRepo
from src.observabilidad import langfuse_obs
from src.observabilidad.langfuse_obs import ObsLangfuse, ObsNula, _enmascarar, crear_desde_env
from src.tools.catalogo_mcp import CatalogoLocalAsync
from src.tools.registro import crear_registro
from tests.observabilidad.test_privacidad import CENTINELA, ESPEC, _accion, _ClienteGuionado


class _Obs:
    def __init__(self, kw):
        self.kw, self.updates = kw, []

    def update(self, **kw):
        self.updates.append(kw)

    def meta(self) -> dict:
        m = dict(self.kw.get("metadata") or {})
        for u in self.updates:
            m.update(u.get("metadata") or {})
        return m


class FakeLangfuse:
    """Imita la parte del cliente v5 que usa la fachada y registra todo lo que recibe."""

    def __init__(self):
        self.observaciones, self.scores, self.excepciones_vistas = [], [], []
        self.flushes = 0

    @contextmanager
    def start_as_current_observation(self, **kw):
        o = _Obs(kw)
        self.observaciones.append(o)
        try:
            yield o
        except BaseException as e:  # lo que vería OpenTelemetry
            self.excepciones_vistas.append(e)
            raise

    def create_score(self, **kw):
        self.scores.append(kw)

    def score_current_trace(self, **kw):
        self.scores.append(kw)

    def flush(self):
        self.flushes += 1

    def de_tipo(self, tipo):
        return [o for o in self.observaciones if o.kw["as_type"] == tipo]


@pytest.fixture
def fake():
    cliente, propagados = FakeLangfuse(), []

    @contextmanager
    def propagar(**kw):
        propagados.append(kw)
        yield
    langfuse_obs.configurar(ObsLangfuse(cliente, propagar))
    cliente.propagados = propagados
    return cliente


# ------------------------------------------------------------------ activación
def test_apagado_sin_claves(monkeypatch):
    monkeypatch.delenv("LANGFUSE_ENABLED", raising=False)
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
    assert isinstance(crear_desde_env(), ObsNula)
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-lf-x")
    assert isinstance(crear_desde_env(), ObsNula)  # falta la secreta


def test_interruptor_apaga_aunque_haya_claves(monkeypatch):
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-lf-x")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-x")
    for valor in ("false", "0", "no", "OFF"):
        monkeypatch.setenv("LANGFUSE_ENABLED", valor)
        assert isinstance(crear_desde_env(), ObsNula)


def test_con_claves_crea_cliente_con_mascara_y_filtro_de_spans(monkeypatch):
    import langfuse
    creados = []

    class _Cliente:
        def __init__(self, **kw):
            creados.append(kw)
    monkeypatch.setattr(langfuse, "Langfuse", _Cliente)
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-lf-x")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-x")
    monkeypatch.delenv("LANGFUSE_ENABLED", raising=False)
    o = crear_desde_env()
    assert isinstance(o, ObsLangfuse) and o.activa
    assert creados[0]["mask"] is _enmascarar
    assert creados[0]["should_export_span"] is langfuse.is_langfuse_span


def test_si_el_sdk_falla_al_iniciar_sigue_sin_observabilidad(monkeypatch):
    import langfuse

    def _roto(**kw):
        raise RuntimeError("sin red")
    monkeypatch.setattr(langfuse, "Langfuse", _roto)
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-lf-x")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-x")
    monkeypatch.delenv("LANGFUSE_ENABLED", raising=False)
    assert isinstance(crear_desde_env(), ObsNula)


def test_mascara_redacta_claves(monkeypatch):
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-muy-secreta-99")
    assert _enmascarar(data={"a": ["x sk-lf-muy-secreta-99"], "b": 3}) == {
        "a": ["x [REDACTADO]"], "b": 3}


# ------------------------------------------------------------------ instrumentación
async def test_flujo_completo_manda_solo_metadatos(tmp_path, monkeypatch, fake):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    salidas = deque([
        _accion(accion="usar_tool", tool="seleccionar_mueble", args={"tipo": CENTINELA}),
        _accion(accion="usar_tool", tool="seleccionar_mueble", args={"tipo": "bajo_mesada"}),
        _accion(accion="usar_tool", tool="calcular_despiece", args={"espec": ESPEC}),
        _accion(accion="proponer_revision", mensaje=f"¿Lo apruebo, {CENTINELA}?"),
    ])
    llm = GeminiLLM(client_factory=lambda key: _ClienteGuionado(salidas))
    registro = crear_registro(CatalogoLocalAsync(CatalogoLocal(Path("data/catalogo"))))
    servicio = ServicioDiseno(construir_grafo(llm, registro, InMemorySaver()),
                              ProyectosRepo(tmp_path / "app.sqlite"))
    r = await servicio.chatear(None, f"Un bajo mesada para {CENTINELA}")
    pid = r.proyecto_id
    await servicio.decidir(pid, "aprobar", f"dale {CENTINELA}")

    # Dos trazas (chat y decisión), las dos en la sesión del proyecto.
    agentes = fake.de_tipo("agent")
    assert [a.kw["name"] for a in agentes] == ["chat", "decision"]
    assert [p["session_id"] for p in fake.propagados] == [pid, pid]
    assert agentes[0].meta() == {"estado": "esperando_aprobacion"}
    assert agentes[1].meta() == {"estado": "finalizado", "decision": "aprobar"}
    # Tools con su resultado; la que falló, con códigos y no con el texto del error.
    tools = fake.de_tipo("tool")
    nombres = [t.kw["name"] for t in tools]
    assert nombres[:3] == ["seleccionar_mueble", "seleccionar_mueble", "calcular_despiece"]
    assert {"optimizar_corte", "exportar_planilla"} <= set(nombres)
    assert tools[0].meta()["ok"] is False and tools[0].meta()["error_codigos"] == ["tipo:literal_error"]
    assert tools[1].meta()["ok"] is True
    # Una generation por decisión del LLM, con modelo y tokens.
    gens = fake.de_tipo("generation")
    assert len(gens) == 4
    assert all(g.kw["model"] == "gemini-3.1-flash-lite" for g in gens)
    assert gens[0].updates[-1]["usage_details"] == {"input": 10, "output": 5}
    assert fake.scores == [{"name": "decision_humana", "value": "aprobar",
                            "data_type": "CATEGORICAL"}]
    # Nada de contenido: ni input/output ni el centinela en ningún lado.
    for o in fake.observaciones:
        assert "input" not in o.kw and "output" not in o.kw
        assert all("input" not in u and "output" not in u for u in o.updates)
    enviado = json.dumps([[o.kw, o.updates] for o in fake.observaciones] + fake.scores
                         + fake.propagados, default=str)
    assert CENTINELA not in enviado


async def test_una_excepcion_se_marca_por_tipo_y_no_llega_al_span(fake):
    o = langfuse_obs.obs()
    with pytest.raises(ValueError, match="dato privado"):
        with o.observacion("x", "tool"):
            raise ValueError("dato privado")
    span = fake.observaciones[0]
    assert span.updates == [{"level": "ERROR", "status_message": "ValueError"}]
    assert fake.excepciones_vistas == []  # OpenTelemetry no ve el mensaje


def test_input_y_output_se_descartan_aunque_se_pasen(fake):
    with langfuse_obs.obs().observacion("x", "span", input="secreto", output="secreto"):
        pass
    assert "input" not in fake.observaciones[0].kw and "output" not in fake.observaciones[0].kw


def test_score_que_falla_no_rompe(fake):
    def _roto(**kw):
        raise RuntimeError("red")
    fake.create_score = _roto
    langfuse_obs.obs().score("task_success", 1, sesion="p1", tipo_dato="BOOLEAN")


async def test_run_eval_manda_scores_por_conversacion(tmp_path, monkeypatch, fake):
    from evals.run_eval import main
    monkeypatch.setenv("TRACES_DIR", str(tmp_path / "trazas"))
    await main(["--modo", "conversacion", "--llm", "fake", "--limite", "4",
                "--salida", str(tmp_path / "out")])
    por_nombre = {}
    for s in fake.scores:
        por_nombre.setdefault(s["name"], []).append(s)
    assert len(por_nombre["task_success"]) == 4
    assert all(s["value"] == 1 and s["data_type"] == "BOOLEAN" and s["session_id"]
               for s in por_nombre["task_success"])
    assert [s["value"] for s in por_nombre["violaciones_criticas"]] == [0, 0, 0, 0]
    assert fake.flushes >= 1


def test_sdk_real_exporta_solo_metadatos():
    """Contrato con el SDK v5 real (sin red): exportador OpenTelemetry en memoria."""
    from langfuse import Langfuse, is_langfuse_span, propagate_attributes
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    exportador = InMemorySpanExporter()
    cliente = Langfuse(public_key="pk-lf-test", secret_key="sk-lf-test",
                       base_url="http://127.0.0.1:9", span_exporter=exportador,
                       mask=_enmascarar, should_export_span=is_langfuse_span)
    o = ObsLangfuse(cliente, propagate_attributes)
    with o.traza("chat", "proyecto-123") as t:
        with o.observacion("calcular_despiece", "tool") as tool:
            tool.update(metadata={"ok": True, "ms": 3}, level=None)
        with o.observacion("llm.gemini", "generation", model="gemini-x") as g:
            g.update(usage_details={"input": 10, "output": 5}, metadata={"valido": True})
        with pytest.raises(ValueError):
            with o.observacion("validar_diseno", "tool"):
                raise ValueError(CENTINELA)
        t.update(metadata={"estado": "finalizado"})
    cliente.flush()
    spans = {s.name: s for s in exportador.get_finished_spans()}
    assert set(spans) == {"chat", "calcular_despiece", "llm.gemini", "validar_diseno"}
    assert all(s.attributes["session.id"] == "proyecto-123" for s in spans.values())
    assert spans["chat"].attributes["langfuse.observation.type"] == "agent"
    assert spans["calcular_despiece"].attributes["langfuse.observation.type"] == "tool"
    gen = spans["llm.gemini"].attributes
    assert gen["langfuse.observation.type"] == "generation"
    assert gen["langfuse.observation.model.name"] == "gemini-x"
    assert json.loads(gen["langfuse.observation.usage_details"]) == {"input": 10, "output": 5}
    error = spans["validar_diseno"]
    assert error.attributes["langfuse.observation.status_message"] == "ValueError"
    assert list(error.events) == []  # sin evento de excepción con el mensaje
    exportado = json.dumps([[dict(s.attributes), [dict(e.attributes or {}) for e in s.events]]
                            for s in spans.values()], default=str)
    assert CENTINELA not in exportado
    assert not any("input" in k or "output" in k.replace("usage_details", "")
                   for s in spans.values() for k in s.attributes)
