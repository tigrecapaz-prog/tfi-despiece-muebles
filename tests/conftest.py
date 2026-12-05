import pytest

from src.observabilidad import langfuse_obs


@pytest.fixture(autouse=True)
def _sin_langfuse(monkeypatch):
    """Ningún test manda datos a Langfuse aunque haya claves en el entorno o en .env."""
    monkeypatch.setenv("LANGFUSE_ENABLED", "false")
    langfuse_obs.configurar(None)
    yield
    langfuse_obs.configurar(None)
