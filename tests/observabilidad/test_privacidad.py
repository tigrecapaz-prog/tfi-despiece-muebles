"""La telemetría lleva sólo metadatos: nunca texto del usuario, del LLM ni claves.

Se corre un flujo completo (servicio + grafo + LLM real con cliente falso) metiendo un dato
centinela en el mensaje del usuario, en los argumentos de una tool, en una salida inválida del
LLM, en una excepción y en el comentario de aprobación, y una clave en el entorno.
"""
import json
from collections import deque
from pathlib import Path
from types import SimpleNamespace

from langgraph.checkpoint.memory import InMemorySaver

from src.agents.grafo import construir_grafo
from src.agents.llm import GeminiLLM
from src.agents.servicio import ServicioDiseno
from src.catalogo.repositorio import CatalogoLocal
from src.memory.proyectos import ProyectosRepo
from src.observabilidad.trazas import Trazador, usar_run_id
from src.tools.catalogo_mcp import CatalogoLocalAsync
from src.tools.registro import crear_registro

CENTINELA = "Zorro-7731"
CLAVE = "AIzaSECRETO-no-debe-salir-0123456789"
ESPEC = dict(tipo="bajo_mesada", ancho_total=800, alto_total=900, profundidad=600,
             material_cuerpo="180TXTMDF18", material_frentes="180TXTMDF18",
             modulos=[dict(ancho=800, frente="puertas", n_puertas=2, estante=True,
                           bisagra="BIS-35-SUP")])
# Únicos campos que puede tener un evento de traza (metadatos, nunca contenido).
CAMPOS_PERMITIDOS = {
    "ts", "run_id", "evento",                                   # sobre
    "tool", "ok", "ms", "error_codigos",                        # tool
    "pasos", "estado", "decision", "agoto_pasos",                              # turno y revisión (enums)
    "proveedor", "modelo", "latency_ms", "input_tokens", "output_tokens", "valido",  # llm
    "error_tipo", "status", "espera_s", "intento", "timeout_s",              # errores del llm
}


def _accion(**kw) -> str:
    if "args" in kw:
        kw["args_json"] = json.dumps(kw.pop("args"))
    return json.dumps(kw)


class _ClienteGuionado:
    """Cliente Gemini falso: cada llamada consume la próxima salida (texto o excepción)."""

    def __init__(self, salidas: deque):
        async def generate_content(**kw):
            s = salidas.popleft()
            if isinstance(s, Exception):
                raise s
            return SimpleNamespace(text=s, usage_metadata=SimpleNamespace(
                prompt_token_count=10, candidates_token_count=5))

        async def aclose():
            pass
        self.aio = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content),
                                   aclose=aclose)


async def test_trazas_sin_contenido_ni_claves(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", CLAVE)
    salidas = deque([
        # turno 1: salida inválida que repite al usuario, y luego un error que filtra la clave
        json.dumps({"accion": CENTINELA}),
        RuntimeError(f"401 clave {CLAVE} rechazada para {CENTINELA}"),
        # turno 2: argumentos con el centinela (error de validación), y el camino feliz
        _accion(accion="usar_tool", tool="seleccionar_mueble", args={"tipo": CENTINELA}),
        _accion(accion="usar_tool", tool="seleccionar_mueble", args={"tipo": "bajo_mesada"}),
        _accion(accion="usar_tool", tool="calcular_despiece", args={"espec": ESPEC}),
        _accion(accion="proponer_revision", mensaje=f"Listo {CENTINELA}, ¿lo apruebo?"),
    ])
    trazas = tmp_path / "trazas"
    trazador = Trazador(trazas)
    llm = GeminiLLM(client_factory=lambda key: _ClienteGuionado(salidas), trazador=trazador)
    registro = crear_registro(CatalogoLocalAsync(CatalogoLocal(Path("data/catalogo"))))
    servicio = ServicioDiseno(construir_grafo(llm, registro, InMemorySaver(), trazador),
                              ProyectosRepo(tmp_path / "app.sqlite"))

    with usar_run_id("r-privacidad"):
        r = await servicio.chatear(None, f"Hola, soy {CENTINELA} y mi clave es {CLAVE}")
        r = await servicio.chatear(r.proyecto_id, f"Un bajo mesada para {CENTINELA}")
        assert r.estado == "esperando_aprobacion"
        r = await servicio.decidir(r.proyecto_id, "aprobar", f"dale {CENTINELA}")
    assert r.estado == "finalizado" and not salidas

    crudo = "".join(p.read_text(encoding="utf-8") for p in trazas.glob("*.jsonl"))
    assert crudo, "el flujo debía dejar trazas"
    assert CENTINELA not in crudo
    assert CLAVE not in crudo
    eventos = [json.loads(linea) for linea in crudo.splitlines()]
    assert {e["evento"] for e in eventos} >= {"llm_called", "llm_error", "llm_fallo", "tool",
                                               "turno"}
    for e in eventos:
        assert set(e) <= CAMPOS_PERMITIDOS, f"campo no permitido en {e['evento']}: {set(e) - CAMPOS_PERMITIDOS}"
    # Los errores siguen siendo diagnosticables por sus códigos.
    tool_mal = next(e for e in eventos if e["evento"] == "tool" and not e["ok"])
    assert tool_mal["error_codigos"] == ["tipo:literal_error"]
    assert next(e for e in eventos if e["evento"] == "llm_error")["error_tipo"] == "RuntimeError"


def test_trazador_redacta_claves_del_entorno(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-super-secreta-123")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-otra-secreta-456")
    t = Trazador(tmp_path)
    t.registrar("x", nota="sk-ant-super-secreta-123 y sk-lf-otra-secreta-456")
    crudo = next(tmp_path.glob("*.jsonl")).read_text(encoding="utf-8")
    assert "secreta" not in crudo and crudo.count("[REDACTADO]") == 2
