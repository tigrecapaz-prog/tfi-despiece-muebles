"""Registro de tools del agente: validación de argumentos, allowlist y handlers del dominio."""
import logging
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, TypeAdapter, ValidationError, WithJsonSchema

from src.catalogo.modelos import Herraje, Placa
from src.catalogo.repositorio import CatalogoError, NoEncontradoError
from src.despiece.bajo_mesada import generar_bajo_mesada
from src.despiece.especs import EspecBajoMesada, EspecPlacard
from src.despiece.herrajes import listar_herrajes
from src.despiece.metodo import Metodo, cargar_metodo
from src.despiece.modelos import DisenoInvalido, ItemHerraje, Pieza, Problema
from src.despiece.placard import generar_placard
from src.despiece.validacion import chequear_piezas, chequear_placas, materiales_del_espec, validar
from src.optimizador.guillotina import ResultadoCorte, optimizar
from src.observabilidad.privacidad import codigos_validacion
from src.tools.catalogo_mcp import CatalogoAsync
from src.tools.colores import AMBIENTES, ESTILOS, normalizar_clave
from src.tools.colores import sugerir_colores as _sugerir_colores
from src.tools.contratos import ErrorDeTool, ResultadoTool, ToolSpec
from src.tools.exportar import (exportar_herrajes_csv, exportar_planilla_csv, plano_svg,
                                resumen_materiales)

logger = logging.getLogger(__name__)

GOLA_POR_DEFECTO = "HAF-GOLA-J-126.25.900"
BARRAL_POR_DEFECTO = "BARRAL-OVAL"
BISAGRA_POR_DEFECTO = "BIS-35-SUP"  # las puertas son superpuestas (regla confirmada)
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
            return ResultadoTool(ok=False, error=f"La tool '{name}' no existe.",
                                 error_codigos=["tool_inexistente"])
        if name not in allowed:
            return ResultadoTool(ok=False, error=f"La tool '{name}' no está permitida para esta skill.",
                                 error_codigos=["tool_no_permitida"])
        tool = self._tools[name]
        try:
            validados = tool.schema.model_validate(args)
            datos = await tool.handler(validados)
            return ResultadoTool(ok=True, datos=datos)
        except ValidationError as e:
            return ResultadoTool(ok=False, error=_mensaje_validacion(e),
                                 error_codigos=codigos_validacion(e))
        except DisenoInvalido as e:
            return ResultadoTool(ok=False, error=_mensaje_diseno(e),
                                 error_codigos=[p.codigo for p in e.problemas] or ["diseno_invalido"])
        except (CatalogoError, ErrorDeTool) as e:
            return ResultadoTool(ok=False, error=str(e), error_codigos=[type(e).__name__])
        except Exception as e:  # noqa: BLE001 - la tool nunca lanza hacia el agente
            logger.exception("Error inesperado en la tool %s", name)
            return ResultadoTool(
                ok=False, error=f"Error interno en la tool '{name}': {type(e).__name__}: {e}",
                error_codigos=[f"interno:{type(e).__name__}"])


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


def _sin_refs(esquema: dict) -> dict:
    """Inserta las definiciones de $defs en cada $ref: el LLM lee el esquema como texto."""
    defs = esquema.get("$defs", {})

    def resolver(nodo):
        if isinstance(nodo, dict):
            if "$ref" in nodo:
                return resolver(defs[nodo["$ref"].rsplit("/", 1)[-1]])
            return {k: resolver(v) for k, v in nodo.items() if k != "$defs"}
        if isinstance(nodo, list):
            return [resolver(v) for v in nodo]
        return nodo
    return resolver(esquema)


# Se valida como dict (cada tool parsea según "tipo"), pero el LLM ve la estructura completa:
# con un `object` sin detalle inventaba la forma (p. ej. módulos como lista de textos).
ESQUEMA_ESPEC = _sin_refs(TypeAdapter(EspecBajoMesada | EspecPlacard).json_schema())


class EspecArgs(BaseModel):
    espec: Annotated[dict, WithJsonSchema(ESQUEMA_ESPEC)]


class ColoresArgs(BaseModel):
    # Las claves salen de reglas_color.yaml; se aceptan sin acentos ("bano", "nordico").
    ambiente: Annotated[Literal[AMBIENTES], BeforeValidator(lambda v: normalizar_clave(v, AMBIENTES))]
    estilo: Annotated[Literal[ESTILOS], BeforeValidator(lambda v: normalizar_clave(v, ESTILOS))]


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


def _bisagra_por_defecto(espec) -> None:
    """Puertas sin bisagra indicada: superpuesta (las correderas, en cambio, las elige el usuario)."""
    if isinstance(espec, EspecBajoMesada):
        for m in espec.modulos:
            if m.frente == "puertas" and m.n_puertas > 0 and not m.bisagra:
                m.bisagra = BISAGRA_POR_DEFECTO
    elif espec.puertas == "batientes" and not espec.bisagra:
        espec.bisagra = BISAGRA_POR_DEFECTO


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
    """Códigos del espec + bisagra/gola/barral por defecto; los desconocidos se omiten (validar los
    reporta). Completa en el espec la bisagra por defecto."""
    _bisagra_por_defecto(espec)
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


async def _resolver_placas(catalogo: CatalogoAsync, codigos) -> dict[str, Placa]:
    out: dict[str, Placa] = {}
    for c in sorted(set(codigos)):
        try:
            out[c] = await catalogo.obtener_placa(c)
        except NoEncontradoError:
            pass  # lo reporta chequear_placas como placa_faltante; otros errores propagan
    return out


class Analisis(BaseModel):
    """Resultado de revisar un diseño completo, igual para validar_diseno y calcular_despiece."""
    problemas: list[Problema]
    piezas: list[Pieza] = []
    herrajes: list[ItemHerraje] = []
    placas: dict[str, Placa] = {}

    @property
    def errores(self) -> list[str]:
        return [p.mensaje for p in self.problemas if p.severidad == "error"]


async def _analizar(catalogo: CatalogoAsync, espec, metodo: Metodo) -> Analisis:
    """Valida, genera las piezas y chequea placas y tamaños: todo error aparece antes del HITL."""
    herrajes = await _resolver_herrajes(catalogo, espec)
    usos = materiales_del_espec(espec)
    placas = await _resolver_placas(catalogo, usos)
    problemas = validar(espec, metodo, herrajes) + chequear_placas(usos, placas)
    if any(p.severidad == "error" for p in problemas):
        return Analisis(problemas=problemas, placas=placas)
    gen = generar_placard if isinstance(espec, EspecPlacard) else generar_bajo_mesada
    try:
        piezas = gen(espec, metodo, herrajes)
        items = listar_herrajes(espec, metodo, herrajes)
    except DisenoInvalido as e:
        return Analisis(problemas=problemas + e.problemas, placas=placas)
    except ValidationError as e:  # una pieza sin tamaño: la red de seguridad de Pieza
        msg = "; ".join(str(x.get("ctx", {}).get("error") or x["msg"]) for x in e.errors())
        return Analisis(problemas=problemas + [Problema(
            codigo="medida_minima", severidad="error",
            mensaje=f"Con estas medidas alguna pieza queda sin tamaño: {msg}")], placas=placas)
    faltan = await _resolver_placas(catalogo, {p.material for p in piezas} - placas.keys())
    placas.update(faltan)
    problemas += chequear_placas({p.material: ["una pieza"] for p in piezas}, placas)
    for p in piezas:  # cada pieza hereda la veta de su placa
        if p.material in placas:
            p.veta = placas[p.material].tiene_veta
    problemas += chequear_piezas(piezas, placas, metodo.descuento_canto_mm)
    return Analisis(problemas=problemas, piezas=piezas, herrajes=items, placas=placas)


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
        return _dump((await _analizar(catalogo, espec, metodo)).problemas)

    async def calcular_despiece(a: EspecArgs):
        espec, metodo = _parsear_espec(a.espec)
        an = await _analizar(catalogo, espec, metodo)
        if an.errores:
            raise ErrorDeTool("El diseño no es factible: " + "; ".join(an.errores))
        return {"piezas": _dump(an.piezas),
                "herrajes": _dump(an.herrajes),
                "advertencias": [p.mensaje for p in an.problemas],
                "espec": espec.model_dump(),  # con anchos de módulo y bisagras completados
                "placas": {c: p.nombre for c, p in sorted(an.placas.items())}}

    async def listar_herrajes_tool(a: EspecArgs):
        espec, metodo = _parsear_espec(a.espec)
        an = await _analizar(catalogo, espec, metodo)
        if an.errores:
            raise ErrorDeTool("El diseño no es factible: " + "; ".join(an.errores))
        return _dump(an.herrajes)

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
