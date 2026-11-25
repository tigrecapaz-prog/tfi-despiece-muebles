import json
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
        async def aclose():
            pass
        self.aio = SimpleNamespace(models=gen, aclose=aclose)


async def test_gemini_con_cliente_stub_traza(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    gen = _Gen('{"n": 3}')
    t = Trazador(tmp_path)
    llm = GeminiLLM(client_factory=lambda key: _GeminiClient(gen), trazador=t)
    assert (await llm.decidir("ins", {"a": 1}, Resp)).n == 3
    assert gen.kw["config"]["response_mime_type"] == "application/json"
    from datetime import datetime, timezone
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
    from datetime import datetime, timezone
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
    from datetime import datetime, timezone
    ev = t.leer(datetime.now(timezone.utc).date())[0]
    assert ev["input_tokens"] == 5 and ev["output_tokens"] == 2


async def test_anthropic_json_invalido_es_jsondecode(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    llm = AnthropicLLM(client_factory=lambda key: SimpleNamespace(messages=_Msgs("no es json")))
    with pytest.raises((ValidationError, json.JSONDecodeError)):
        await llm.decidir("i", {}, Resp)
