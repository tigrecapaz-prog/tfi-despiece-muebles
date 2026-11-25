"""Cliente async del catálogo: por MCP (CatalogoMCP) o local (CatalogoLocalAsync)."""
import json
from typing import Protocol

from mcp import Client

from src.catalogo.modelos import Canto, Herraje, Placa
from src.catalogo.repositorio import CatalogoError, CatalogoLocal, NoEncontradoError


class CatalogoAsync(Protocol):
    async def obtener_placa(self, codigo: str) -> Placa: ...
    async def buscar_placas(self, **filtros) -> list[Placa]: ...
    async def obtener_herraje(self, codigo: str) -> Herraje: ...
    async def buscar_herrajes(self, tipo: str, marca: str | None = None) -> list[Herraje]: ...
    async def listar_cantos(self, color: str | None = None) -> list[Canto]: ...


class CatalogoMCP:
    """Un Client MCP por llamada (sin estado compartido)."""

    def __init__(self, url: str):
        self.url = url

    async def _llamar(self, nombre: str, args: dict):
        args = {k: v for k, v in args.items() if v is not None}
        try:
            async with Client(self.url) as c:
                res = await c.call_tool(nombre, args)
        except CatalogoError:
            raise
        except Exception as e:
            raise CatalogoError(f"No se pudo consultar el catálogo MCP: {e}") from e
        if res.is_error:
            msg = res.content[0].text if res.content else "Error del catálogo MCP."
            if "No existe" in msg:
                raise NoEncontradoError(msg)
            raise CatalogoError(msg)
        # Las listas llegan como un bloque de texto por elemento: se leen del
        # contenido estructurado ({"result": [...]}); los dicts, de content[0].
        estructurado = res.structured_content
        if isinstance(estructurado, dict) and "result" in estructurado:
            return estructurado["result"]
        return json.loads(res.content[0].text)

    async def obtener_placa(self, codigo: str) -> Placa:
        return Placa.model_validate(await self._llamar("obtener_placa", {"codigo": codigo}))

    async def buscar_placas(self, **filtros) -> list[Placa]:
        datos = await self._llamar("buscar_placas", filtros)
        return [Placa.model_validate(d) for d in datos]

    async def obtener_herraje(self, codigo: str) -> Herraje:
        return Herraje.model_validate(await self._llamar("obtener_herraje", {"codigo": codigo}))

    async def buscar_herrajes(self, tipo: str, marca: str | None = None) -> list[Herraje]:
        datos = await self._llamar("buscar_herrajes", {"tipo": tipo, "marca": marca})
        return [Herraje.model_validate(d) for d in datos]

    async def listar_cantos(self, color: str | None = None) -> list[Canto]:
        datos = await self._llamar("listar_cantos", {"color": color})
        return [Canto.model_validate(d) for d in datos]


class CatalogoLocalAsync:
    """Adaptador async sobre CatalogoLocal, para tests."""

    def __init__(self, local: CatalogoLocal):
        self._local = local

    async def obtener_placa(self, codigo: str) -> Placa:
        return self._local.obtener_placa(codigo)

    async def buscar_placas(self, **filtros) -> list[Placa]:
        return self._local.buscar_placas(**filtros)

    async def obtener_herraje(self, codigo: str) -> Herraje:
        return self._local.obtener_herraje(codigo)

    async def buscar_herrajes(self, tipo: str, marca: str | None = None) -> list[Herraje]:
        return self._local.buscar_herrajes(tipo, marca)

    async def listar_cantos(self, color: str | None = None) -> list[Canto]:
        return self._local.listar_cantos(color)
