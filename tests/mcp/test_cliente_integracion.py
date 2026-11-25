"""Integración: servidor MCP real en subproceso + CatalogoMCP."""
import os
import socket
import subprocess
import sys
import time

import pytest

from src.catalogo.modelos import Canto, Herraje, Placa
from src.catalogo.repositorio import CatalogoError, CatalogoLocal
from src.tools.catalogo_mcp import CatalogoLocalAsync, CatalogoMCP

pytestmark = pytest.mark.integration


def _puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def url():
    puerto = _puerto_libre()
    env = {**os.environ, "MCP_HOST": "127.0.0.1", "MCP_PORT": str(puerto)}
    proc = subprocess.Popen(
        [sys.executable, "-m", "mcp_catalogo.server"],
        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        limite = time.time() + 15
        while time.time() < limite:
            if proc.poll() is not None:
                pytest.fail("El servidor MCP terminó antes de aceptar conexiones")
            try:
                with socket.create_connection(("127.0.0.1", puerto), timeout=0.5):
                    break
            except OSError:
                time.sleep(0.2)
        else:
            pytest.fail("El servidor MCP no respondió en 15 s")
        yield f"http://127.0.0.1:{puerto}/mcp"
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


async def test_obtener_placa_por_mcp(url):
    placa = await CatalogoMCP(url).obtener_placa("233IMPMDP18")
    assert isinstance(placa, Placa)
    assert placa.largo == 2750


async def test_buscar_placas_por_mcp(url):
    placas = await CatalogoMCP(url).buscar_placas(espesor=18)
    assert placas and all(isinstance(p, Placa) for p in placas)


async def test_herrajes_por_mcp(url):
    hs = await CatalogoMCP(url).buscar_herrajes("corredera")
    assert hs and isinstance(hs[0], Herraje)
    assert (await CatalogoMCP(url).obtener_herraje(hs[0].codigo)).codigo == hs[0].codigo


async def test_error_se_convierte_en_catalogo_error(url):
    with pytest.raises(CatalogoError, match="NO-EXISTE"):
        await CatalogoMCP(url).obtener_herraje("NO-EXISTE")


async def test_catalogo_local_async():
    cat = CatalogoLocalAsync(CatalogoLocal("data/catalogo"))
    assert (await cat.obtener_placa("233IMPMDP18")).largo == 2750
    with pytest.raises(CatalogoError):
        await cat.obtener_herraje("NO-EXISTE")


async def test_cantos_por_mcp(url):
    cantos = await CatalogoMCP(url).listar_cantos()
    assert cantos and all(isinstance(c, Canto) for c in cantos)
    assert len(cantos) == len(CatalogoLocal("data/catalogo").listar_cantos())
