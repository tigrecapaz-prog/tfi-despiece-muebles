"""Servidor MCP del catálogo de materiales y herrajes (streamable-http)."""
import os
from pathlib import Path

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from src.catalogo.repositorio import CatalogoError, CatalogoLocal

if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv()  # antes de leer CATALOGO_DIR / MCP_HOST / MCP_PORT

mcp = MCPServer("catalogo-muebles")

_DIR = Path(os.environ.get("CATALOGO_DIR", "data/catalogo"))
catalogo = CatalogoLocal(_DIR)


def _atender(fn, *args):
    """Ejecuta la consulta; los errores de catálogo salen como error MCP (is_error)."""
    try:
        return fn(*args)
    except CatalogoError as e:
        raise ToolError(str(e)) from e


def _dump(items) -> list[dict]:
    return [i.model_dump(mode="json") for i in items]


@mcp.tool()
def buscar_placas(
    texto: str | None = None,
    tiene_veta: bool | None = None,
    espesor: float | None = None,
    familia: str | None = None,
) -> list[dict]:
    """Busca placas de melamina por texto libre, veta, espesor (mm) y familia."""
    return _dump(catalogo.buscar_placas(texto, tiene_veta, espesor, familia))


@mcp.tool()
def obtener_placa(codigo: str) -> dict:
    """Devuelve una placa (medidas en mm) por su código."""
    return _atender(catalogo.obtener_placa, codigo).model_dump(mode="json")


@mcp.tool()
def buscar_herrajes(tipo: str, marca: str | None = None) -> list[dict]:
    """Busca herrajes por tipo (corredera, bisagra, gola_aluminio, kit_corrediza, barral) y marca."""
    return _dump(catalogo.buscar_herrajes(tipo, marca))


@mcp.tool()
def obtener_herraje(codigo: str) -> dict:
    """Devuelve un herraje por su código."""
    return _atender(catalogo.obtener_herraje, codigo).model_dump(mode="json")


@mcp.tool()
def listar_cantos(color: str | None = None) -> list[dict]:
    """Lista los cantos, opcionalmente filtrando por color."""
    return _dump(catalogo.listar_cantos(color))


if __name__ == "__main__":
    mcp.run(
        transport="streamable-http",
        host=os.environ.get("MCP_HOST", "127.0.0.1"),
        port=int(os.environ.get("MCP_PORT", "8001")),
    )
