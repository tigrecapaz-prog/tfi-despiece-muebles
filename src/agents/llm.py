"""Adaptador LLM: el modelo solo devuelve JSON estructurado (Pydantic); no calcula nada."""
from __future__ import annotations

import asyncio
import json
import os
import re
import time
from pathlib import Path
from typing import Any, Callable, Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from src.observabilidad.langfuse_obs import obs
from src.observabilidad.privacidad import describir_error
from src.observabilidad.trazas import Trazador

T = TypeVar("T", bound=BaseModel)

_ERRORES_REINTENTABLES = (ValidationError, json.JSONDecodeError)

# Tope de salida: una decisión es un JSON chico. Sin tope, un modelo que entra en bucle genera
# hasta su máximo (65k tokens en Gemini Flash-Lite): minutos de espera y costo para un JSON roto.
MAX_TOKENS_SALIDA = 4096
# Límite de cuota (HTTP 429, p. ej. 15 pedidos/minuto en el nivel gratuito de Gemini):
# se espera lo que indica el proveedor y se reintenta unas pocas veces antes de fallar.
MAX_REINTENTOS_CUOTA = 3
ESPERA_MAX_CUOTA_S = 65.0
# Timeout por llamada, con un reintento. Gemini flash-lite responde en 1-6 s pero el nivel
# gratuito tuvo picos de 25-35 s (corrida real del 05/12); Claude con razonamiento puede tardar
# legítimamente más, por eso el valor depende del proveedor. LLM_TIMEOUT_S lo reemplaza.
# La demora del intento cortado SÍ cuenta en la latencia (la espera el usuario); la espera por
# cuota (429) no.
MAX_REINTENTOS_TIMEOUT = 1


def _timeout_s(defecto: float) -> float:
    try:
        valor = float(os.getenv("LLM_TIMEOUT_S", ""))
    except ValueError:
        return defecto
    return valor if valor > 0 else defecto


_RE_ESPERA = re.compile(r"retry in ([\d.]+)\s*s|retryDelay'?:\s*'?([\d.]+)s", re.IGNORECASE)


def _espera_por_cuota(error: Exception, intento: int = 0) -> float | None:
    """Segundos a esperar si el error es pasajero; None si no conviene reintentar.

    429 (cuota): lo que indica el proveedor. 503 (modelo saturado, "high demand"): espera
    creciente de 5, 10 y 20 s."""
    codigo = getattr(error, "code", None) or getattr(error, "status_code", None)
    if codigo == 503:
        return min(5.0 * 2 ** intento, ESPERA_MAX_CUOTA_S)
    if codigo != 429:
        return None
    m = _RE_ESPERA.search(str(error))
    espera = float(m.group(1) or m.group(2)) if m else 20.0
    return min(espera + 1.0, ESPERA_MAX_CUOTA_S)


class LLMError(Exception):
    """El LLM no devolvio una decision valida tras el reintento."""


class LLM(Protocol):
    async def decidir(self, instrucciones: str, payload: dict, schema: type[T]) -> T: ...


class FakeLLM:
    def __init__(self, respuestas: list[BaseModel | Exception]) -> None:
        self._respuestas = list(respuestas)
        self.llamadas: list[dict] = []

    async def decidir(self, instrucciones: str, payload: dict, schema: type[T]) -> T:
        self.llamadas.append({"instrucciones": instrucciones, "payload": payload, "schema": schema})
        if not self._respuestas:
            raise RuntimeError("FakeLLM sin respuestas pendientes")
        r = self._respuestas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r  # type: ignore[return-value]


class _LLMReal:
    proveedor = ""
    timeout_defecto_s = 30.0

    def __init__(self, modelo: str | None = None, client_factory: Callable[[str], Any] | None = None,
                 trazador: Trazador | None = None) -> None:
        self._modelo = modelo
        self._client_factory = client_factory
        self.trazador = trazador

    @property
    def modelo(self) -> str:
        return self._modelo or self._modelo_default()

    def _modelo_default(self) -> str:  # pragma: no cover
        raise NotImplementedError

    async def _llamar(self, instrucciones, payload, schema) -> tuple[str, int | None, int | None]:
        """Devuelve (texto JSON crudo, tokens de entrada, tokens de salida)."""
        raise NotImplementedError  # pragma: no cover

    _dormir = staticmethod(asyncio.sleep)

    async def decidir(self, instrucciones: str, payload: dict, schema: type[T]) -> T:
        # Una `generation` por decisión (con sus reintentos por cuota): modelo, tokens y estado.
        with obs().observacion(f"llm.{self.proveedor}", "generation", model=self.modelo) as gen:
            return await self._decidir(instrucciones, payload, schema, gen)

    async def _decidir(self, instrucciones: str, payload: dict, schema: type[T], gen) -> T:
        intento, timeouts = 0, 0
        inicio = time.perf_counter()
        while True:
            limite = _timeout_s(self.timeout_defecto_s)
            try:
                texto, tin, tout = await asyncio.wait_for(
                    self._llamar(instrucciones, payload, schema), timeout=limite)
                break
            except TimeoutError as e:
                if timeouts < MAX_REINTENTOS_TIMEOUT:
                    timeouts += 1
                    # `inicio` no se reinicia: el intento cortado cuenta en la latencia.
                    self._trazar("llm_timeout", inicio, gen, timeout_s=limite, intento=timeouts)
                    continue
                self._trazar("llm_error", inicio, gen, **describir_error(e))
                raise
            except Exception as e:
                espera = _espera_por_cuota(e, intento)
                if espera is not None and intento < MAX_REINTENTOS_CUOTA:
                    intento += 1
                    self._trazar("llm_rate_limited", inicio, gen, espera_s=espera, intento=intento)
                    await self._dormir(espera)
                    inicio = time.perf_counter()  # la espera por cuota no cuenta en la latencia
                    continue
                self._trazar("llm_error", inicio, gen, **describir_error(e))
                raise
        # Los tokens se registran aunque el JSON no valide: el reintento también cuesta.
        try:
            respuesta = schema.model_validate_json(texto)
        except _ERRORES_REINTENTABLES as e:
            self._trazar("llm_called", inicio, gen, input_tokens=tin, output_tokens=tout,
                         valido=False, **describir_error(e))
            raise
        self._trazar("llm_called", inicio, gen, input_tokens=tin, output_tokens=tout, valido=True)
        return respuesta

    def _trazar(self, evento: str, inicio: float, gen=None, **datos) -> None:
        if self.trazador is not None:
            self.trazador.registrar(
                evento, proveedor=self.proveedor, modelo=self.modelo,
                latency_ms=round((time.perf_counter() - inicio) * 1000), **datos)
        if gen is not None:
            _actualizar_generacion(gen, self.proveedor, evento, datos)


def _actualizar_generacion(gen, proveedor: str, evento: str, datos: dict) -> None:
    """Pasa a la `generation` de Langfuse los mismos metadatos que van al JSONL."""
    if evento == "llm_rate_limited":
        gen.update(metadata={"reintentos_cuota": datos["intento"]})
    elif evento == "llm_timeout":
        gen.update(metadata={"timeouts": datos["intento"], "timeout_s": datos["timeout_s"]})
    elif evento == "llm_error":
        gen.update(level="ERROR", status_message=datos.get("error_tipo"),
                   metadata={k: v for k, v in datos.items() if k in ("error_tipo", "status")})
    elif evento == "llm_called":
        uso = {k: v for k, v in (("input", datos.get("input_tokens")),
                                 ("output", datos.get("output_tokens"))) if isinstance(v, int)}
        meta = {"proveedor": proveedor, "valido": datos["valido"]}
        if not datos["valido"]:
            meta["error_tipo"] = datos.get("error_tipo")
        gen.update(usage_details=uso or None, metadata=meta,
                   level=None if datos["valido"] else "WARNING",
                   status_message=None if datos["valido"] else datos.get("error_tipo"))


class GeminiLLM(_LLMReal):
    proveedor = "gemini"
    timeout_defecto_s = 10.0

    def _modelo_default(self) -> str:
        return os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")

    async def _llamar(self, instrucciones, payload, schema):
        api_key = os.getenv("GEMINI_API_KEY", "")
        if not api_key:
            raise RuntimeError("Falta GEMINI_API_KEY: configurala en el entorno o en .env")
        if self._client_factory:
            client = self._client_factory(api_key)
        else:
            from google import genai
            client = genai.Client(api_key=api_key)
        try:
            response = await client.aio.models.generate_content(
                model=self.modelo,
                contents=json.dumps(payload, ensure_ascii=False),
                config={"system_instruction": instrucciones, "temperature": 0,
                        "max_output_tokens": MAX_TOKENS_SALIDA,
                        "response_mime_type": "application/json",
                        "response_json_schema": schema.model_json_schema()},
            )
            meta = getattr(response, "usage_metadata", None)
            tin = getattr(meta, "prompt_token_count", None) if meta else None
            tout = getattr(meta, "candidates_token_count", None) if meta else None
            return response.text, tin, tout
        finally:
            await client.aio.aclose()


class AnthropicLLM(_LLMReal):
    proveedor = "anthropic"
    timeout_defecto_s = 60.0

    def _modelo_default(self) -> str:
        return os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")

    async def _llamar(self, instrucciones, payload, schema):
        api_key = os.getenv("ANTHROPIC_API_KEY", "")
        if not api_key:
            raise RuntimeError("Falta ANTHROPIC_API_KEY: configurala en el entorno o en .env")
        if self._client_factory:
            client = self._client_factory(api_key)
        else:
            import anthropic
            client = anthropic.AsyncAnthropic(api_key=api_key)
        try:
            response = await client.messages.create(
                # el razonamiento adaptativo de Claude cuenta dentro de max_tokens: margen amplio
                model=self.modelo, max_tokens=16000,
                system=instrucciones + "\nRespondé sólo JSON válido conforme al schema provisto, sin texto alrededor.",
                messages=[{"role": "user", "content": json.dumps(
                    {"input": payload, "schema": schema.model_json_schema()}, ensure_ascii=False)}],
            )
        finally:
            cerrar = getattr(client, "close", None)
            if cerrar:
                await cerrar()
        if response.stop_reason == "refusal":
            raise ValueError("Claude rechazó la solicitud")
        texto = "".join(b.text for b in response.content if b.type == "text").strip()
        texto = texto.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        usage = getattr(response, "usage", None)
        return texto, getattr(usage, "input_tokens", None), getattr(usage, "output_tokens", None)


def crear_llm_desde_env(trazador: Trazador | None = None) -> LLM:
    proveedor = os.getenv("LLM_PROVIDER", "gemini").lower().strip()
    if trazador is None:
        trazador = Trazador(Path(os.getenv("TRACES_DIR", "traces")))
    if proveedor == "gemini":
        return GeminiLLM(trazador=trazador)
    if proveedor == "anthropic":
        return AnthropicLLM(trazador=trazador)
    raise ValueError(f"LLM_PROVIDER no soportado: {proveedor!r} (usar gemini o anthropic)")


async def decidir_con_reintento(llm: LLM, instrucciones: str, payload: dict, schema: type[T]) -> T:
    try:
        return await llm.decidir(instrucciones, payload, schema)
    except _ERRORES_REINTENTABLES:
        pass
    try:
        return await llm.decidir(instrucciones, payload, schema)
    except _ERRORES_REINTENTABLES as e:
        raise LLMError("El modelo no devolvió una respuesta válida tras reintentar") from e
