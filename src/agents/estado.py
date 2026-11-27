"""Estado del grafo de diseño (se persiste con el checkpointer por thread_id = proyecto)."""
import operator
from typing import Annotated, Literal, TypedDict

EstadoDiseno = Literal["conversando", "esperando_aprobacion", "finalizado", "descartado"]


class DisenoState(TypedDict):
    # Mensajes: {"rol": "usuario"|"asistente"|"tool", "contenido": ...}; los de tool llevan
    # además "tool" y "ok". El reducer acumula: cada nodo devuelve sólo los nuevos.
    mensajes: Annotated[list[dict], operator.add]
    tipo: str | None
    espec: dict | None
    despiece: dict | None
    resultado_corte: dict | None
    planilla_csv: str | None
    herrajes_csv: str | None
    planos_svg: list[str] | None
    estado: EstadoDiseno
    pasos: int
