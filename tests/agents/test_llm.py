import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import BaseModel, ValidationError

from src.agents.llm import (
    AnthropicLLM, FakeLLM, GeminiLLM, LLMError, crear_llm_desde_env,
    decidir_con_reintento,
)
from src.observabilidad.trazas import Trazador


class Resp(BaseModel):
    n: int


def _val_error():
    try:
        Resp.model_validate({"n": "x"})
    except ValidationError as e:
        return e
    raise AssertionError("debia fallar")


async def test_reintento_recupera():
    ok = Resp(n=1)
    llm = FakeLLM([_val_error(), ok])
    assert await decidir_con_reintento(llm, "i", {}, Resp) == ok
    assert len(llm.llamadas) == 2


async def test_reintento_json_invalido():
    llm = FakeLLM([json.JSONDecodeError("m", "d", 0), Resp(n=2)])
    assert (await decidir_con_reintento(llm, "i", {}, Resp)).n == 2


async def test_dos_errores_lanzan_llmerror():
    llm = FakeLLM([_val_error(), _val_error()])
    with pytest.raises(LLMError) as ei:
        await decidir_con_reintento(llm, "i", {}, Resp)
    assert isinstance(ei.value.__cause__, ValidationError)
    assert len(llm.llamadas) == 2


async def test_otras_excepciones_propagan():
    llm = FakeLLM([KeyError("boom")])
    with pytest.raises(KeyError):
        await decidir_con_reintento(llm, "i", {}, Resp)
    assert len(llm.llamadas) == 1


async def test_fake_registra_llamadas():
    llm = FakeLLM([Resp(n=5)])
    await llm.decidir("ins", {"a": 1}, Resp)
    assert llm.llamadas[0]["instrucciones"] == "ins"
    assert llm.llamadas[0]["payload"] == {"a": 1}


def test_crear_desde_env_usa_traces_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("TRACES_DIR", str(tmp_path / "tr"))
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    llm = crear_llm_desde_env()
    assert llm.trazador is not None
    assert llm.trazador.directorio == Path(tmp_path / "tr")
    monkeypatch.delenv("TRACES_DIR")
    assert crear_llm_desde_env().trazador.directorio == Path("traces")


def test_crear_desde_env(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    assert isinstance(crear_llm_desde_env(), GeminiLLM)
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    assert isinstance(crear_llm_desde_env(), AnthropicLLM)
    monkeypatch.setenv("LLM_PROVIDER", "otro")
    with pytest.raises(ValueError):
        crear_llm_desde_env()


async def test_gemini_sin_clave(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        await GeminiLLM().decidir("i", {}, Resp)


async def test_anthropic_sin_clave(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        await AnthropicLLM().decidir("i", {}, Resp)


class _Gen:
    def __init__(self, text, fail=False):
        self.text, self.fail = text, fail

    async def generate_content(self, **kw):
        self.kw = kw
        if self.fail:
            raise ConnectionError("red")
        return SimpleNamespace(
            text=self.text,
            usage_metadata=SimpleNamespace(prompt_token_count=11, candidates_token_count=7))


class _GeminiClient:
    def __init__(self, gen):
        self.cerrado = False

        async def aclose():
            self.cerrado = True
        self.aio = SimpleNamespace(models=gen, aclose=aclose)


async def test_gemini_con_cliente_stub_traza(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    gen = _Gen('{"n": 3}')
    t = Trazador(tmp_path)
    llm = GeminiLLM(client_factory=lambda key: _GeminiClient(gen), trazador=t)
    assert (await llm.decidir("ins", {"a": 1}, Resp)).n == 3
    assert gen.kw["config"]["response_mime_type"] == "application/json"
    ev = t.leer(datetime.now(timezone.utc).date())[0]
    assert ev["evento"] == "llm_called"
    assert ev["input_tokens"] == 11 and ev["output_tokens"] == 7
    assert "latency_ms" in ev and ev["modelo"]


async def test_gemini_error_traza_llm_error(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    t = Trazador(tmp_path)
    llm = GeminiLLM(client_factory=lambda key: _GeminiClient(_Gen("", fail=True)), trazador=t)
    with pytest.raises(ConnectionError):
        await llm.decidir("i", {}, Resp)
    assert t.leer(datetime.now(timezone.utc).date())[0]["evento"] == "llm_error"


class _Msgs:
    def __init__(self, text):
        self.text = text

    async def create(self, **kw):
        self.kw = kw
        return SimpleNamespace(
            stop_reason="end_turn",
            content=[SimpleNamespace(type="text", text=self.text)],
            usage=SimpleNamespace(input_tokens=5, output_tokens=2))


async def test_anthropic_con_cliente_stub(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    msgs = _Msgs('```json\n{"n": 9}\n```')
    t = Trazador(tmp_path)
    llm = AnthropicLLM(client_factory=lambda key: SimpleNamespace(messages=msgs), trazador=t)
    assert (await llm.decidir("i", {}, Resp)).n == 9
    ev = t.leer(datetime.now(timezone.utc).date())[0]
    assert ev["input_tokens"] == 5 and ev["output_tokens"] == 2


async def test_anthropic_json_invalido_es_jsondecode(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    llm = AnthropicLLM(client_factory=lambda key: SimpleNamespace(messages=_Msgs("no es json")))
    with pytest.raises((ValidationError, json.JSONDecodeError)):
        await llm.decidir("i", {}, Resp)


async def test_gemini_cierra_cliente_en_exito_y_error(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    for gen, exc in ((_Gen('{"n": 1}'), None), (_Gen("", fail=True), ConnectionError)):
        cliente = _GeminiClient(gen)
        llm = GeminiLLM(client_factory=lambda key, c=cliente: c)
        if exc:
            with pytest.raises(exc):
                await llm.decidir("i", {}, Resp)
        else:
            await llm.decidir("i", {}, Resp)
        assert cliente.cerrado


async def test_anthropic_cierra_cliente_en_exito_y_error(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")

    class Boom(_Msgs):
        async def create(self, **kw):
            raise ConnectionError("red")

    for msgs, exc in ((_Msgs('{"n": 1}'), None), (Boom(""), ConnectionError)):
        estado = {"cerrado": False}

        async def close():
            estado["cerrado"] = True

        cliente = SimpleNamespace(messages=msgs, close=close)
        llm = AnthropicLLM(client_factory=lambda key, c=cliente: c)
        if exc:
            with pytest.raises(exc):
                await llm.decidir("i", {}, Resp)
        else:
            await llm.decidir("i", {}, Resp)
        assert estado["cerrado"]


async def test_tokens_se_registran_aunque_el_json_no_valide(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    t = Trazador(tmp_path)
    llm = GeminiLLM(client_factory=lambda key: _GeminiClient(_Gen('{"n": "x"}')), trazador=t)
    with pytest.raises(ValidationError):
        await llm.decidir("i", {}, Resp)
    ev = t.leer(datetime.now(timezone.utc).date())
    assert [e["evento"] for e in ev] == ["llm_called"]
    assert ev[0]["input_tokens"] == 11 and ev[0]["output_tokens"] == 7 and ev[0]["valido"] is False


async def test_anthropic_tokens_en_respuesta_invalida(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    t = Trazador(tmp_path)
    llm = AnthropicLLM(client_factory=lambda key: SimpleNamespace(messages=_Msgs("no es json")),
                       trazador=t)
    with pytest.raises((ValidationError, json.JSONDecodeError)):
        await llm.decidir("i", {}, Resp)
    ev = t.leer(datetime.now(timezone.utc).date())[0]
    assert ev["evento"] == "llm_called" and ev["input_tokens"] == 5 and ev["valido"] is False


class _Error429(Exception):
    """Imita google.genai.errors.ClientError: atributo code y el retryDelay en el mensaje."""
    code = 429


class _GenConCuota:
    def __init__(self, fallas: int):
        self.fallas, self.llamadas = fallas, 0

    async def generate_content(self, **kw):
        self.kw, self.llamadas = kw, self.llamadas + 1
        if self.llamadas <= self.fallas:
            raise _Error429("429 RESOURCE_EXHAUSTED. Please retry in 7.5s. "
                            "'retryDelay': '7s'")
        return SimpleNamespace(text='{"n": 1}', usage_metadata=SimpleNamespace(
            prompt_token_count=1, candidates_token_count=1))


async def test_gemini_reintenta_ante_429_respetando_la_espera(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    esperas = []

    async def dormir(s):
        esperas.append(s)
    gen = _GenConCuota(fallas=2)
    t = Trazador(tmp_path)
    llm = GeminiLLM(client_factory=lambda key: _GeminiClient(gen), trazador=t)
    monkeypatch.setattr(llm, "_dormir", dormir)
    assert (await llm.decidir("i", {}, Resp)).n == 1
    assert gen.llamadas == 3 and len(esperas) == 2 and all(7.5 <= s <= 9 for s in esperas)
    eventos = [e["evento"] for e in t.leer(datetime.now(timezone.utc).date())]
    assert eventos.count("llm_rate_limited") == 2 and eventos[-1] == "llm_called"


async def test_gemini_429_persistente_termina_en_error(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")

    async def dormir(s):
        pass
    llm = GeminiLLM(client_factory=lambda key: _GeminiClient(_GenConCuota(fallas=99)))
    monkeypatch.setattr(llm, "_dormir", dormir)
    with pytest.raises(_Error429):
        await llm.decidir("i", {}, Resp)


async def test_gemini_limita_tokens_de_salida(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    gen = _Gen('{"n": 3}')
    await GeminiLLM(client_factory=lambda key: _GeminiClient(gen)).decidir("i", {}, Resp)
    assert gen.kw["config"]["max_output_tokens"] == 4096



class _Error503(Exception):
    code = 503


class _GenSaturado:
    def __init__(self, fallas):
        self.fallas, self.llamadas = fallas, 0

    async def generate_content(self, **kw):
        self.llamadas += 1
        if self.llamadas <= self.fallas:
            raise _Error503("503 UNAVAILABLE. This model is currently experiencing high demand.")
        return SimpleNamespace(text='{"n": 2}', usage_metadata=None)


async def test_gemini_reintenta_ante_503_con_espera_creciente(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    esperas = []

    async def dormir(s):
        esperas.append(s)
    gen = _GenSaturado(fallas=2)
    llm = GeminiLLM(client_factory=lambda key: _GeminiClient(gen))
    monkeypatch.setattr(llm, "_dormir", dormir)
    assert (await llm.decidir("i", {}, Resp)).n == 2
    assert gen.llamadas == 3 and esperas[0] < esperas[1]


# ------------------------------------------------------------------ timeout con un reintento
class _GenLento:
    """Las primeras `lentas` llamadas se cuelgan; las demás responden enseguida."""

    def __init__(self, lentas: int):
        self.lentas, self.llamadas, self.canceladas = lentas, 0, 0

    async def generate_content(self, **kw):
        self.llamadas += 1
        if self.llamadas <= self.lentas:
            try:
                await asyncio.sleep(30)
            except asyncio.CancelledError:
                self.canceladas += 1
                raise
        return SimpleNamespace(text='{"n": 4}', usage_metadata=SimpleNamespace(
            prompt_token_count=3, candidates_token_count=2))


async def test_timeout_reintenta_una_vez_y_la_demora_cuenta_en_la_latencia(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("LLM_TIMEOUT_S", "0.2")
    gen, cerrados = _GenLento(lentas=1), []
    t = Trazador(tmp_path)

    def fabrica(key):
        c = _GeminiClient(gen)
        cerrados.append(c)
        return c
    llm = GeminiLLM(client_factory=fabrica, trazador=t)
    assert (await llm.decidir("i", {}, Resp)).n == 4
    assert gen.llamadas == 2 and gen.canceladas == 1
    assert all(c.cerrado for c in cerrados)  # el pedido cortado también cierra su cliente
    ev = t.leer(datetime.now(timezone.utc).date())
    assert [e["evento"] for e in ev] == ["llm_timeout", "llm_called"]
    assert ev[0]["timeout_s"] == 0.2 and ev[0]["intento"] == 1
    # Honesto: la latencia de la decisión incluye el intento cortado, no sólo el que respondió.
    assert ev[1]["latency_ms"] >= 200


async def test_dos_timeouts_seguidos_terminan_en_error(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("LLM_TIMEOUT_S", "0.05")
    gen = _GenLento(lentas=5)
    t = Trazador(tmp_path)
    llm = GeminiLLM(client_factory=lambda key: _GeminiClient(gen), trazador=t)
    with pytest.raises(TimeoutError):
        await llm.decidir("i", {}, Resp)
    assert gen.llamadas == 2  # un solo reintento
    ev = t.leer(datetime.now(timezone.utc).date())
    assert [e["evento"] for e in ev] == ["llm_timeout", "llm_error"]
    assert ev[1]["error_tipo"] == "TimeoutError"


def test_timeout_por_defecto_segun_proveedor_y_configurable(monkeypatch):
    from src.agents.llm import _timeout_s
    assert GeminiLLM.timeout_defecto_s == 10.0
    assert AnthropicLLM.timeout_defecto_s == 60.0  # el razonamiento de Claude tarda más
    monkeypatch.delenv("LLM_TIMEOUT_S", raising=False)
    assert _timeout_s(10.0) == 10.0
    monkeypatch.setenv("LLM_TIMEOUT_S", "25")
    assert _timeout_s(10.0) == 25.0
    for invalido in ("", "abc", "0", "-3"):
        monkeypatch.setenv("LLM_TIMEOUT_S", invalido)
        assert _timeout_s(10.0) == 10.0


async def test_la_espera_por_cuota_no_cuenta_en_la_latencia(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")

    async def dormir_lento(s):
        await asyncio.sleep(0.3)  # simula la espera de un 429
    t, gen = Trazador(tmp_path), _GenConCuota(fallas=1)
    llm = GeminiLLM(client_factory=lambda key: _GeminiClient(gen), trazador=t)
    monkeypatch.setattr(llm, "_dormir", dormir_lento)
    await llm.decidir("i", {}, Resp)
    llamado = [e for e in t.leer(datetime.now(timezone.utc).date()) if e["evento"] == "llm_called"]
    assert llamado[0]["latency_ms"] < 300
