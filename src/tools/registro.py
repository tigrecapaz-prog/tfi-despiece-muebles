"""Registro de tools del agente: validación de argumentos, allowlist y handlers del dominio."""
import logging
from typing import Any, Literal

from pydantic import BaseModel, ValidationError

from src.catalogo.modelos import Herraje
from src.catalogo.repositorio import CatalogoError, NoEncontradoError
from src.despiece.bajo_mesada import generar_bajo_mesada
from src.despiece.especs import EspecBajoMesada, EspecPlacard
from src.despiece.herrajes import listar_herrajes
from src.despiece.metodo import Metodo, cargar_metodo
from src.despiece.modelos import DisenoInvalido, ItemHerraje, Pieza
from src.despiece.placard import generar_placard
from src.despiece.validacion import validar
from src.optimizador.guillotina import ResultadoCorte, optimizar
from src.tools.catalogo_mcp import CatalogoAsync
from src.tools.colores import sugerir_colores as _sugerir_colores
from src.tools.contratos import ErrorDeTool, ResultadoTool, ToolSpec
from src.tools.exportar import (exportar_herrajes_csv, exportar_planilla_csv, plano_svg,
                                resumen_materiales)

logger = logging.getLogger(__name__)

GOLA_POR_DEFECTO = "HAF-GOLA-J-126.25.900"
BARRAL_POR_DEFECTO = "BARRAL-OVAL"
_SKILLS = {"bajo_mesada": "bajo-mesada", "vanitory": "vanitory", "placard": "placard"}


class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, ToolSpec] = {}

    def register(self, tool: ToolSpec) -> None:
        if tool.name in self._tools:
            raise ValueError(f"Tool duplicada: {tool.name}")
        self._tools[tool.name] = tool

    def describe(self, names: list[str]) -> list[dict]:
        return [{"name": t.name, "description": t.description,
                 "parameters_schema": t.schema.model_json_schema()}
                for n in names if (t := self._tools.get(n))]

    async def execute(self, name: str, args: dict, allowed: list[str]) -> ResultadoTool:
        # Los permisos los define el manifiesto de la skill, nunca el LLM.
        if name not in self._tools:
            return ResultadoTool(ok=False, error=f"La tool '{name}' no existe.")
        if name not in allowed:
            return ResultadoTool(ok=False, error=f"La tool '{name}' no está permitida para esta skill.")
        tool = self._tools[name]
        try:
            validados = tool.schema.model_validate(args)
            datos = await tool.handler(validados)
            return ResultadoTool(ok=True, datos=datos)
        except ValidationError as e:
            return ResultadoTool(ok=False, error=_mensaje_validacion(e))
        except DisenoInvalido as e:
            return ResultadoTool(ok=False, error=_mensaje_diseno(e))
        except (CatalogoError, ErrorDeTool) as e:
            return ResultadoTool(ok=False, error=str(e))
        except Exception as e:  # noqa: BLE001 - la tool nunca lanza hacia el agente
            logger.exception("Error inesperado en la tool %s", name)
            return ResultadoTool(
                ok=False, error=f"Error interno en la tool '{name}': {type(e).__name__}: {e}")


def _mensaje_validacion(e: ValidationError) -> str:
    partes = []
    for err in e.errors():
        campo = ".".join(str(x) for x in err["loc"]) or "(entrada)"
        partes.append(f"Campo '{campo}': {err['msg']}")
    return "Argumentos inválidos. " + "; ".join(partes)


def _mensaje_diseno(e: DisenoInvalido) -> str:
    return "; ".join(p.mensaje for p in e.problemas) or str(e)


# --------------------------------------------------------------------- argumentos
class SeleccionarArgs(BaseModel):
    tipo: Literal["bajo_mesada", "placard", "vanitory"]


class BuscarArgs(BaseModel):
    tipo: Literal["placas", "herrajes", "cantos"]
    filtros: dict = {}


class EspecArgs(BaseModel):
    espec: dict


class ColoresArgs(BaseModel):
    ambiente: str
    estilo: str


class PiezasArgs(BaseModel):
    piezas: list[dict]


class ExportarArgs(BaseModel):
    piezas: list[dict]
    herrajes: list[dict] | None = None
    resultado: dict | None = None


# --------------------------------------------------------------------- helpers
def _parsear_espec(espec: dict) -> tuple[EspecBajoMesada | EspecPlacard, Metodo]:
    tipo = espec.get("tipo")
    if tipo in ("bajo_mesada", "vanitory"):
        return EspecBajoMesada.model_validate(espec), cargar_metodo(tipo)
    if tipo == "placard":
        return EspecPlacard.model_validate(espec), cargar_metodo(tipo)
    raise ErrorDeTool(f"Tipo de mueble desconocido: {tipo!r}. Usá bajo_mesada, vanitory o placard.")


def _codigos(espec) -> set[str]:
    cods: set[str] = set()
    if isinstance(espec, EspecBajoMesada):
        for m in espec.modulos:
            cods.update(c for c in (m.corredera, m.bisagra) if c)
    else:
        cods.update(c for c in (espec.kit_corrediza, espec.bisagra) if c)
        cods.update(c.corredera for c in espec.cuerpos if c.corredera)
    return cods


async def _resolver_herrajes(catalogo: CatalogoAsync, espec) -> dict[str, Herraje]:
    """Códigos del espec + gola/barral por defecto; los desconocidos se omiten (validar los reporta)."""
    cods = _codigos(espec)
    if isinstance(espec, EspecBajoMesada):
        if espec.tirador == "gola_aluminio":
            cods.add(GOLA_POR_DEFECTO)
    elif any(c.barral for c in espec.cuerpos):
        cods.add(BARRAL_POR_DEFECTO)
    out: dict[str, Herraje] = {}
    for c in sorted(cods):
        try:
            out[c] = await catalogo.obtener_herraje(c)
        except NoEncontradoError:
            pass  # lo reporta validar como herraje_faltante; otros errores de catálogo propagan
    return out


async def _aplicar_veta(catalogo: CatalogoAsync, piezas: list[Pieza]) -> None:
    """Cada pieza hereda `veta` de la placa de su material; material fuera del catálogo: sin veta."""
    for m in sorted({p.material for p in piezas}):
        try:
            veta = (await catalogo.obtener_placa(m)).tiene_veta
        except NoEncontradoError:
            continue  # otros errores de catálogo propagan
        for p in piezas:
            if p.material == m:
                p.veta = veta


def _dump(items) -> list[dict]:
    return [i.model_dump() for i in items]


# --------------------------------------------------------------------- registro
def crear_registro(catalogo: CatalogoAsync) -> ToolRegistry:
    async def seleccionar_mueble(a: SeleccionarArgs):
        return {"tipo": a.tipo, "skill": _SKILLS[a.tipo]}

    async def buscar_catalogo(a: BuscarArgs):
        try:
            if a.tipo == "placas":
                return _dump(await catalogo.buscar_placas(**a.filtros))
            if a.tipo == "herrajes":
                return _dump(await catalogo.buscar_herrajes(**a.filtros))
            return _dump(await catalogo.listar_cantos(**a.filtros))
        except TypeError as e:
            raise ErrorDeTool(f"Filtros inválidos para {a.tipo}: {e}") from e

    async def validar_diseno(a: EspecArgs):
        espec, metodo = _parsear_espec(a.espec)
        herrajes = await _resolver_herrajes(catalogo, espec)
        return _dump(validar(espec, metodo, herrajes))

    async def calcular_despiece(a: EspecArgs):
        espec, metodo = _parsear_espec(a.espec)
        herrajes = await _resolver_herrajes(catalogo, espec)
        problemas = validar(espec, metodo, herrajes)
        errores = [p.mensaje for p in problemas if p.severidad == "error"]
        if errores:
            raise ErrorDeTool("El diseño no es factible: " + "; ".join(errores))
        gen = generar_placard if isinstance(espec, EspecPlacard) else generar_bajo_mesada
        piezas = gen(espec, metodo, herrajes)
        await _aplicar_veta(catalogo, piezas)
        return {"piezas": _dump(piezas),
                "herrajes": _dump(listar_herrajes(espec, metodo, herrajes)),
                "advertencias": [p.mensaje for p in problemas]}

    async def listar_herrajes_tool(a: EspecArgs):
        espec, metodo = _parsear_espec(a.espec)
        herrajes = await _resolver_herrajes(catalogo, espec)
        return _dump(listar_herrajes(espec, metodo, herrajes))

    async def sugerir_colores(a: ColoresArgs):
        placas = await catalogo.buscar_placas()
        return _dump(_sugerir_colores(a.ambiente, a.estilo, placas))

    async def optimizar_corte(a: PiezasArgs):
        piezas = [Pieza.model_validate(p) for p in a.piezas]
        placas = {}
        for m in sorted({p.material for p in piezas}):
            placas[m] = await catalogo.obtener_placa(m)
        res = optimizar(piezas, placas, Metodo().descuento_canto_mm)
        return {**res.model_dump(), "resumen": resumen_materiales(piezas, res)}

    async def exportar_planilla(a: ExportarArgs):
        piezas = [Pieza.model_validate(p) for p in a.piezas]
        datos: dict[str, Any] = {
            "planilla_csv": exportar_planilla_csv(piezas, Metodo().descuento_canto_mm)}
        if a.herrajes is not None:
            datos["herrajes_csv"] = exportar_herrajes_csv(
                [ItemHerraje.model_validate(h) for h in a.herrajes])
        resultado = ResultadoCorte.model_validate(a.resultado) if a.resultado else None
        datos["planos_svg"] = [plano_svg(p) for p in resultado.placas] if resultado else []
        return datos

    reg = ToolRegistry()
    for nombre, desc, schema, handler in [
        ("seleccionar_mueble",
         "Elige el tipo de mueble a diseñar (bajo_mesada, placard o vanitory) y devuelve la skill "
         "correspondiente. Usala apenas el usuario defina qué quiere diseñar.",
         SeleccionarArgs, seleccionar_mueble),
        ("buscar_catalogo",
         "Busca en el catálogo real de placas, herrajes o cantos, con filtros opcionales (placas: "
         "texto, tiene_veta, espesor, familia; herrajes: tipo, marca). Usala para ofrecer opciones "
         "o confirmar códigos antes de armar el diseño; nunca inventes códigos.",
         BuscarArgs, buscar_catalogo),
        ("validar_diseno",
         "Revisa si un diseño (espec en JSON) es factible y devuelve la lista de problemas con "
         "severidad error o advertencia. Usala antes de calcular el despiece y ante cualquier cambio.",
         EspecArgs, validar_diseno),
        ("calcular_despiece",
         "Calcula el despiece completo (piezas con medidas finales y herrajes) de un diseño. Falla "
         "con el detalle si el diseño no es factible. Usala cuando el diseño esté validado; nunca "
         "calcules medidas vos mismo.",
         EspecArgs, calcular_despiece),
        ("listar_herrajes",
         "Lista los herrajes necesarios (correderas, bisagras, kits, gola, barral) con cantidades "
         "para un diseño. Usala para responder qué herrajes hay que comprar.",
         EspecArgs, listar_herrajes_tool),
        ("sugerir_colores",
         "Sugiere combinaciones de placa de cuerpo y frentes del catálogo según ambiente (cocina, "
         "baño, dormitorio) y estilo (nordico, moderno, calido, clasico). Usala cuando el usuario "
         "no sepa qué colores elegir.",
         ColoresArgs, sugerir_colores),
        ("optimizar_corte",
         "Acomoda las piezas del despiece en las placas del catálogo minimizando desperdicio y "
         "devuelve placas usadas, aprovechamiento y resumen de materiales. Usala después de "
         "calcular_despiece.",
         PiezasArgs, optimizar_corte),
        ("exportar_planilla",
         "Genera la planilla de corte en CSV, el CSV de herrajes (si se pasan) y los planos SVG de "
         "cada placa (si se pasa el resultado de optimizar_corte). Usala al final, para entregar "
         "los archivos.",
         ExportarArgs, exportar_planilla),
    ]:
        reg.register(ToolSpec(nombre, desc, schema, handler))
    return reg
