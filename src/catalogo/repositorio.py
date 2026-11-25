"""Repositorio local del catálogo (JSON en disco, validado con Pydantic)."""
import json
from pathlib import Path

from src.catalogo.modelos import Canto, Herraje, Placa


class CatalogoError(Exception):
    """Código inexistente o dato de catálogo inválido."""


class NoEncontradoError(CatalogoError):
    """El código pedido no existe en el catálogo."""


class CatalogoLocal:
    def __init__(self, directorio: Path):
        directorio = Path(directorio)
        self._placas = {p.codigo: p for p in self._cargar(directorio / "placas.json", Placa)}
        self._herrajes = {h.codigo: h for h in self._cargar(directorio / "herrajes.json", Herraje)}
        self._cantos = self._cargar(directorio / "cantos.json", Canto)

    @staticmethod
    def _cargar(ruta: Path, modelo):
        try:
            datos = json.loads(ruta.read_text(encoding="utf-8"))
            return [modelo.model_validate(d) for d in datos]
        except (OSError, ValueError) as e:
            raise CatalogoError(f"No se pudo cargar {ruta.name}: {e}") from e

    def obtener_placa(self, codigo: str) -> Placa:
        try:
            return self._placas[codigo]
        except KeyError:
            raise NoEncontradoError(f"No existe la placa '{codigo}' en el catálogo.") from None

    def buscar_placas(
        self,
        texto: str | None = None,
        tiene_veta: bool | None = None,
        espesor: float | None = None,
        familia: str | None = None,
    ) -> list[Placa]:
        res = []
        for p in self._placas.values():
            if texto and texto.lower() not in f"{p.nombre} {p.linea} {p.textura} {p.codigo}".lower():
                continue
            if tiene_veta is not None and p.tiene_veta != tiene_veta:
                continue
            if espesor is not None and p.espesor != espesor:
                continue
            if familia is not None and p.familia != familia:
                continue
            res.append(p)
        return res

    def obtener_herraje(self, codigo: str) -> Herraje:
        try:
            return self._herrajes[codigo]
        except KeyError:
            raise NoEncontradoError(f"No existe el herraje '{codigo}' en el catálogo.") from None

    def buscar_herrajes(self, tipo: str, marca: str | None = None) -> list[Herraje]:
        return [
            h for h in self._herrajes.values()
            if h.tipo == tipo and (marca is None or h.marca.lower() == marca.lower())
        ]

    def listar_cantos(self, color: str | None = None) -> list[Canto]:
        if color is None:
            return list(self._cantos)
        return [c for c in self._cantos if color.lower() in c.color.lower()]
