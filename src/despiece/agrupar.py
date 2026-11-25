"""Utilidades compartidas entre generadores."""
from src.despiece.modelos import Pieza


def agrupar(piezas: list[Pieza]) -> list[Pieza]:
    """Suma cantidad de piezas idénticas, conservando el orden de aparición."""
    grupos: dict[str, Pieza] = {}
    for p in piezas:
        clave = p.model_dump_json(exclude={"cantidad"})
        if clave in grupos:
            grupos[clave].cantidad += p.cantidad
        else:
            grupos[clave] = p.model_copy()
    return list(grupos.values())
