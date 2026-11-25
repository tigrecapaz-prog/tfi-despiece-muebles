"""Tests de las funciones de tool del servidor MCP (llamadas directas)."""
import pytest

from mcp_catalogo import server
from src.catalogo.modelos import Herraje, Placa
from mcp.server.mcpserver.exceptions import ToolError


def test_obtener_placa_devuelve_dict_validable():
    d = server.obtener_placa("233IMPMDP18")
    assert Placa.model_validate(d).largo == 2750


def test_buscar_placas_devuelve_lista_de_dicts():
    res = server.buscar_placas(espesor=18)
    assert res and all(isinstance(Placa.model_validate(p), Placa) for p in res)


def test_obtener_herraje_y_buscar_herrajes():
    todos = server.buscar_herrajes("corredera")
    assert todos
    h = server.obtener_herraje(todos[0]["codigo"])
    assert Herraje.model_validate(h).tipo == "corredera"


def test_listar_cantos():
    assert isinstance(server.listar_cantos(), list)


def test_herraje_inexistente_produce_error():
    with pytest.raises(ToolError, match="NO-EXISTE"):
        server.obtener_herraje("NO-EXISTE")


def test_placa_inexistente_produce_error():
    with pytest.raises(ToolError):
        server.obtener_placa("NO-EXISTE")
