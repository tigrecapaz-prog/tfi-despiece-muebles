# Agente de despiece de muebles — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Agente conversacional que, a partir de las medidas del hueco y opciones en lenguaje llano, produce despiece con cantos, lista de herrajes, optimización de corte en placas enteras y planilla, con aprobación humana antes de exportar.

**Architecture:** Agente único LangGraph. Todo cálculo (despiece, validación, herrajes, corte) es código Python determinista que recibe datos ya resueltos (`Placa`, `Herraje`); el LLM sólo decide qué preguntar y qué tool llamar. Las reglas de construcción viven como datos (`metodo.yaml`) dentro de cada skill. El catálogo se sirve por MCP.

**Tech Stack:** Python ≥ 3.12, Pydantic 2, LangGraph 1.x + `langgraph-checkpoint-sqlite` (AsyncSqliteSaver), FastAPI, Streamlit, `mcp` ≥ 2 (`MCPServer` / `Client`), `google-genai` (Gemini por defecto), `anthropic` (alternativa), pytest + pytest-asyncio, PyYAML, httpx.

**Spec:** `docs/superpowers/specs/2026-11-16-agente-despiece-design.md` · Base de conocimiento: `docs/investigacion/2026-11-16-estandares-diseno-muebles.md` · Patrones de referencia del curso: `../mi-primer-proyecto/clase13_laboratorio/agente_c13/app/{tools,skills,llm}.py`, `../mi-primer-proyecto/clase13_demos_mcp/mcp_as_server/03_server_v2.py`.

## Cronograma (reemplaza el del spec; hoy 25/11)

| Fase | Fechas | Tareas |
|---|---|---|
| 1. Núcleo determinista | 25/11 – 01/12 | 1–10 |
| 2. Agente | 02/12 – 08/12 | 11–17 |
| 3. Calidad y entrega | 09/12 – 13/12 | 18–19 |
| Entrega | **14/12** | tag `v1.0-tfi` |

Cada fase deja software funcionando y testeado: al final de la Fase 1 existe una librería que calcula despiece + corte + planilla sin LLM.

## Global Constraints

- Unidades: **milímetros** en todo el código; medidas como `float` (permite 899,5).
- Descuento por canto: **2 mm por cada lado con canto**; canto **sólo en lo visible**; frentes y puertas: 4 lados.
- Luz de frentes **2 mm** (frente = módulo − 2; 2 mm entre frentes contiguos). Puertas superpuestas.
- Fondo trasero **5,5 mm clavado**. Fondo de cajón **5,5 mm ranurado**: ranura 5 mm, penetra **4 mm por lado**.
- Zócalo **100 mm**. Ancho máx. de módulo bajo mesada **900 mm**; luz máx. de estante **900 mm**.
- Placa Faplac **1830 × 2750 mm**; tamaño de placa siempre por producto, nunca fijo en código.
- Placard con corredizas: interior **80 mm** menos profundo que los laterales.
- El LLM **nunca** calcula medidas. Toda medida sale de funciones testeadas.
- Sin credenciales reales en el repo; `.env.example` documenta todas las variables.
- Textos al usuario en español rioplatense neutro.
- Cada regla de datos cita su fuente (`fuente:` en YAML/JSON).
- Commits frecuentes; mensajes terminan con `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Push a `origin main` al cerrar cada tarea.
- Comandos: `pytest` desde la raíz del repo (`pytest.ini` con `pythonpath = .`); imports `from src.<paquete>...`.

## Review Focus

1. Medidas en otras unidades o con coma ("1,20 m", "60 cm") → se normalizan a mm; texto no numérico → error claro. *Test en Tarea 1.*
2. Pieza más grande que la placa (p. ej. lateral de 2800) → error explícito con la pieza, no un bucle ni una placa "fantasma". *Test en Tarea 9.*
3. Anchos de módulos que no suman el ancho del hueco → error que dice la diferencia en mm. *Test en Tarea 7.*
4. Reanudar un proyecto pausado en revisión después de reiniciar el servidor → el checkpointer SQLite lo recupera. *Test en Tarea 15.*
5. El LLM devuelve JSON inválido o pide una tool inexistente → un reintento y luego mensaje al usuario; el grafo no se rompe. *Tests en Tareas 14 y 15.*

---

## Estructura de archivos

```
requirements.txt · pytest.ini · .env.example · Dockerfile · docker-compose.yml · README.md
src/
  despiece/   medidas.py modelos.py especs.py metodo.py bajo_mesada.py cajones.py placard.py validacion.py herrajes.py
  optimizador/ guillotina.py
  catalogo/   modelos.py repositorio.py
  tools/      exportar.py colores.py catalogo_mcp.py contratos.py registro.py
  agents/     skills.py llm.py acciones.py estado.py grafo.py servicio.py
  memory/     proyectos.py
  observabilidad/ trazas.py
  skills/     bajo-mesada/ placard/ vanitory/ combinacion-colores/   (skill.yaml, instructions.md, examples.json, resources/, metodo.yaml)
mcp_catalogo/ server.py
app/          api.py cliente_api.py ui.py
data/catalogo/ placas.json cantos.json herrajes.json
evals/        run_eval.py metricas.py dataset/ resultados/
tests/        espejo de src/ (tests/despiece/..., tests/agents/..., ...)
```

---

## Fase 1 — Núcleo determinista

### Tarea 1: Proyecto base, medidas y modelo de pieza

**Files:**
- Create: `requirements.txt`, `pytest.ini`, `.env.example`, `src/__init__.py` y `__init__.py` en cada subpaquete de `src/`
- Create: `src/despiece/medidas.py`, `src/despiece/modelos.py`
- Test: `tests/despiece/test_medidas.py`, `tests/despiece/test_modelos.py`

**Interfaces:**
- Produces: `normalizar_medida(valor: str | int | float) -> float`; tipo `Medida = Annotated[float, BeforeValidator(normalizar_medida)]`; `Pieza` (Pydantic) con campos `designacion: str, cantidad: int, largo_final: float, ancho_final: float, espesor: float, material: str, canto_l1/canto_l2/canto_a1/canto_a2: bool = False, veta: bool = False` y métodos `largo_corte(descuento_mm: float) -> float`, `ancho_corte(descuento_mm: float) -> float`; `Problema(codigo: str, mensaje: str, severidad: Literal["error","advertencia"])`; `ItemHerraje(codigo: str, descripcion: str, cantidad: float, unidad: Literal["u","par","m","barra"])`; excepción `DisenoInvalido(Exception)` con atributo `problemas: list[Problema]`.
- Convención: `l1/l2` son los cantos que corren a lo largo del **largo** (descuentan del ancho); `a1/a2` corren a lo largo del **ancho** (descuentan del largo). Igual que OpenCutList.

- [ ] **Step 1:** `requirements.txt`: `pydantic>=2.8,<3`, `PyYAML>=6,<7`, `python-dotenv>=1,<2`, `langgraph>=1.0,<2`, `langgraph-checkpoint-sqlite>=2,<4`, `aiosqlite`, `fastapi>=0.115,<1`, `uvicorn[standard]>=0.30,<1`, `httpx>=0.27,<1`, `mcp>=2,<3`, `google-genai>=1,<2`, `anthropic>=2,<3`, `streamlit>=1.40,<2`, `pytest>=8`, `pytest-asyncio>=0.24`. `pytest.ini`: `pythonpath = .`, `testpaths = tests`, `asyncio_mode = auto`, marker `integration`. `.env.example`: `LLM_PROVIDER=gemini`, `GEMINI_API_KEY=`, `GEMINI_MODEL=gemini-3.1-flash-lite`, `ANTHROPIC_API_KEY=`, `ANTHROPIC_MODEL=claude-sonnet-5-5`, `MCP_CATALOGO_URL=http://127.0.0.1:8001/mcp`, `DB_PATH=data/app.sqlite`, `TRACES_DIR=traces`, `API_URL=http://127.0.0.1:8000`, `PRECIO_INPUT_USD_MTOK=`, `PRECIO_OUTPUT_USD_MTOK=`. Crear venv e instalar: `python -m venv .venv && .venv/Scripts/pip install -r requirements.txt`.
- [ ] **Step 2: Tests que fallan**

```python
# tests/despiece/test_medidas.py
@pytest.mark.parametrize("entrada,esperado", [
    ("600", 600), (600, 600), ("600 mm", 600), ("60 cm", 600), ("60cm", 600),
    ("1,20 m", 1200), ("1.2m", 1200), ("899,5", 899.5)])
def test_normaliza_a_milimetros(entrada, esperado):
    assert normalizar_medida(entrada) == esperado

@pytest.mark.parametrize("entrada", ["", "abc", "-5", "0"])
def test_rechaza_medidas_invalidas(entrada):
    with pytest.raises(ValueError):
        normalizar_medida(entrada)

# tests/despiece/test_modelos.py
def test_corte_descuenta_2mm_por_lado_con_canto():
    p = Pieza(designacion="puerta", cantidad=2, largo_final=798, ancho_final=398, espesor=18,
              material="X", canto_l1=True, canto_l2=True, canto_a1=True, canto_a2=True)
    assert (p.largo_corte(2), p.ancho_corte(2)) == (794, 394)

def test_lateral_con_canto_frontal_solo_descuenta_ancho():
    p = Pieza(designacion="lateral", cantidad=2, largo_final=800, ancho_final=600, espesor=18,
              material="X", canto_l1=True)
    assert (p.largo_corte(2), p.ancho_corte(2)) == (800, 598)
```

- [ ] **Step 3:** Correr `pytest tests/despiece -v` → FAIL (módulos inexistentes).
- [ ] **Step 4:** Implementar `medidas.py` (regex sobre número con coma o punto + sufijo opcional `mm|cm|m`; resultado > 0) y `modelos.py`.
- [ ] **Step 5:** `pytest tests/despiece -v` → PASS.
- [ ] **Step 6:** Commit `feat: proyecto base, normalización de medidas y modelo de pieza` + push.

### Tarea 2: Catálogo de materiales y herrajes (datos + repositorio local)

**Files:**
- Create: `src/catalogo/modelos.py`, `src/catalogo/repositorio.py`, `data/catalogo/placas.json`, `data/catalogo/cantos.json`, `data/catalogo/herrajes.json`
- Test: `tests/catalogo/test_repositorio.py`

**Interfaces:**
- Produces: `Placa(codigo, proveedor, nombre, linea, textura, espesor: float, largo: float, ancho: float, tiene_veta: bool, familia: Literal["liso","madera","piedra","fantasia"], tono: Literal["claro","medio","oscuro"], fuente: str)`; `Canto(codigo, espesor: float, ancho: float, color: str, fuente)`; `ReglaCorredera(modo: Literal["juego_lateral","descuento_total"], valor_mm: float, largos_mm: list[int])`; `ReglaCorrediza(solape_mm: float, descuento_alto_mm: float)`; `Herraje(codigo, marca, modelo, tipo: Literal["corredera","bisagra","gola_aluminio","kit_corrediza","barral"], regla_corredera: ReglaCorredera | None, regla_corrediza: ReglaCorrediza | None, largo_barra_mm: float | None, stock_ar: bool, fuente: str)`.
- Produces: `CatalogoLocal(directorio: Path)` con `obtener_placa(codigo) -> Placa`, `buscar_placas(texto: str | None = None, tiene_veta: bool | None = None, espesor: float | None = None, familia: str | None = None) -> list[Placa]`, `obtener_herraje(codigo) -> Herraje`, `buscar_herrajes(tipo: str, marca: str | None = None) -> list[Herraje]`, `listar_cantos(color: str | None = None) -> list[Canto]`; `CatalogoError(Exception)` para códigos inexistentes.

- [ ] **Step 1: Cargar datos semilla.** `placas.json`: ≥ 12 diseños Faplac leídos de `faplaconline.com.ar/home/c/ar_melaminas` (código tipo `233IMPMDP18`, nombre, línea, textura), 18 mm, 2750 × 1830; `tiene_veta=true` y `familia="madera"` para líneas de madera (p. ej. Nature, Maderas clásicas, Nórdica), `false` para Lisos; incluir *Blanco* liso y *Ártico*, y un fondo `FONDO-MDF-55-BL` 5,5 mm 2600 × 1830 (`fuente` = página de fondos Faplac). `herrajes.json` (citar catálogo Häfele/ficha con página): `TEL-GEN` telescópica `juego_lateral 13`, largos 250–550 cada 50; `HAF-MATRIX-S` `descuento_total 75` (pág. 8.31); `HET-QUADRO-V6` `juego_lateral 10.5`; `BIS-35-SUP` bisagra cazoleta superpuesta; `HAF-GOLA-J-126.25.900` gola aluminio, `largo_barra_mm 3000`; `KIT-CORR-GEN` `solape 35`, `descuento_alto 30` (fuente web [W]); `BARRAL-OVAL` `largo_barra_mm 3000`. `cantos.json`: 0,45 / 1 / 2 mm × 22 mm para blanco y cada diseño cargado.
- [ ] **Step 2: Tests que fallan**

```python
def test_placa_faplac_tiene_tamano_del_producto(cat):
    p = cat.obtener_placa("233IMPMDP18")
    assert (p.largo, p.ancho, p.espesor) == (2750, 1830, 18)

def test_filtra_por_veta(cat):
    assert cat.buscar_placas(tiene_veta=True) and all(p.tiene_veta for p in cat.buscar_placas(tiene_veta=True))

def test_regla_telescopica(cat):
    r = cat.obtener_herraje("TEL-GEN").regla_corredera
    assert (r.modo, r.valor_mm, min(r.largos_mm), max(r.largos_mm)) == ("juego_lateral", 13, 250, 550)

def test_codigo_inexistente(cat):
    with pytest.raises(CatalogoError):
        cat.obtener_herraje("NO-EXISTE")
```
(`cat` = fixture `CatalogoLocal(Path("data/catalogo"))`.)

- [ ] **Step 3:** `pytest tests/catalogo -v` → FAIL.
- [ ] **Step 4:** Implementar modelos y `CatalogoLocal` (carga JSON una vez, valida con Pydantic).
- [ ] **Step 5:** `pytest tests/catalogo -v` → PASS.
- [ ] **Step 6:** Commit `feat: catálogo local de placas, cantos y herrajes` + push.

### Tarea 3: Método de construcción y bajo mesada (casco, puertas, estante, zócalo)

**Files:**
- Create: `src/despiece/especs.py`, `src/despiece/metodo.py`, `src/despiece/bajo_mesada.py`, `src/skills/bajo-mesada/metodo.yaml`
- Test: `tests/despiece/test_bajo_mesada.py`

**Interfaces:**
- Consumes: `Pieza`, `Medida`, `DisenoInvalido` (T1); `Herraje` (T2).
- Produces: `Metodo` (Pydantic, todos con default) = `espesor_placa 18, descuento_canto_mm 2, luz_frentes_mm 2, espesor_fondo 5.5, fondo_cajon_espesor 5.5, fondo_cajon_penetracion_mm 4, zocalo_mm 100, travesano_superior_mm 80, travesanos_superiores 2, travesano_frontal_mm 40, ancho_max_modulo_mm 900, luz_max_estante_mm 900, retiro_estante_mm 20, holgura_estante_mm 2, alto_caja_menos_frente_mm 20, margen_corredera_mm 10, gola_hueco_mm 62, gola_tira_horizontal_mm 50, reserva_corredizas_mm 80, altura_baulera_mm 450, holgura_frente_interior_mm 2`; `cargar_metodo(tipo: Literal["bajo_mesada","placard","vanitory"]) -> Metodo` (lee `src/skills/<carpeta>/metodo.yaml`).
- Produces: `ModuloBajo(ancho: Medida, frente: Literal["puertas","cajones"], n_puertas: int = 0, alturas_cajones: list[Medida] = [], estante: bool = False, corredera: str | None = None, bisagra: str | None = None)`; `EspecBajoMesada(tipo: Literal["bajo_mesada","vanitory"], ancho_total: Medida, alto_total: Medida, profundidad: Medida, modulos: list[ModuloBajo], material_cuerpo: str, material_frentes: str, material_fondo: str = "FONDO-MDF-55-BL", con_fondo: bool = True, tirador: Literal["tirador","gola_melamina","gola_aluminio","push"] = "tirador")`; `dividir_en_modulos(ancho_total: float, ancho_max: float) -> list[float]` (módulos iguales mínimos); `generar_bajo_mesada(espec: EspecBajoMesada, metodo: Metodo, herrajes: dict[str, Herraje]) -> list[Pieza]`.
- Reglas (alto caja `H = alto_total − zocalo`, `W` módulo, `D` profundidad, `e` espesor): lateral ×2 `H×D` canto l1; piso `(W−2e)×D` canto l1; travesaños superiores ×2 `(W−2e)×80`; travesaño frontal ×1 `(W−2e)×40`; fondo `H×W` 5,5 sin canto (si `con_fondo`); puertas `n` de `(H−2) × ((W−2−2(n−1))/n)` 4 cantos; estante `(W−2e−2) × (D−20)` canto l1; zócalo `W×100` sin canto. Piezas iguales se agrupan sumando `cantidad`.

- [ ] **Step 1: Test que falla** (reproduce el módulo de 800 de `data/referencias/cocina listado.csv`)

```python
def test_modulo_800_dos_puertas_con_estante():
    espec = EspecBajoMesada(tipo="bajo_mesada", ancho_total=800, alto_total=900, profundidad=600,
        material_cuerpo="BL", material_frentes="BL",
        modulos=[ModuloBajo(ancho=800, frente="puertas", n_puertas=2, estante=True, bisagra="BIS-35-SUP")])
    piezas = {p.designacion: p for p in generar_bajo_mesada(espec, cargar_metodo("bajo_mesada"), {})}
    def m(n): p = piezas[n]; return (p.cantidad, p.largo_final, p.ancho_final)
    assert m("lateral") == (2, 800, 600) and piezas["lateral"].canto_l1
    assert m("piso") == (1, 764, 600)
    assert m("travesaño superior") == (2, 764, 80)
    assert m("travesaño frontal") == (1, 764, 40)
    assert m("fondo") == (1, 800, 800) and piezas["fondo"].espesor == 5.5
    assert m("puerta") == (2, 798, 398) and all([piezas["puerta"].canto_l1, piezas["puerta"].canto_a2])
    assert m("estante") == (1, 762, 580)
    assert m("zócalo") == (1, 800, 100)

def test_dividir_en_modulos():
    assert dividir_en_modulos(1800, 900) == [900, 900]
    assert dividir_en_modulos(2000, 900) == pytest.approx([666.67, 666.67, 666.67], abs=0.01)
```

- [ ] **Step 2:** `pytest tests/despiece/test_bajo_mesada.py -v` → FAIL.
- [ ] **Step 3:** Implementar `especs.py`, `metodo.py`, `metodo.yaml` (con `fuente:` por clave: U/R según base de conocimiento) y `generar_bajo_mesada` (frente `cajones` lanza `NotImplementedError` hasta T4).
- [ ] **Step 4:** → PASS. Commit `feat: método de construcción y despiece de bajo mesada` + push.

### Tarea 4: Cajones y correderas

**Files:**
- Create: `src/despiece/cajones.py`
- Modify: `src/despiece/bajo_mesada.py` (frente `cajones`)
- Test: `tests/despiece/test_cajones.py`

**Interfaces:**
- Consumes: `Metodo`, `Herraje.regla_corredera` (T2/T3).
- Produces: `ancho_caja_exterior(ancho_interior: float, corredera: Herraje) -> float` (`juego_lateral`: `ancho_interior − 2·valor`; `descuento_total`: `ancho_interior − valor`); `elegir_largo_corredera(profundidad_util: float, corredera: Herraje) -> int` (mayor largo ≤ profundidad_util; si ninguno → `DisenoInvalido` con código `corredera_no_entra`); `generar_cajones(ancho_interior: float, profundidad_util: float, alturas_frentes: list[float], ancho_frente: float, corredera: Herraje, metodo: Metodo, material_cuerpo: str, material_frente: str) -> list[Pieza]`.
- Designaciones: `frente cajón`, `lateral cajón`, `frente interior cajón` (frente y contrafrente de la caja), `fondo cajón`.
- Reglas: por cajón: frente visible `alto_i × ancho_frente` 4 cantos; laterales caja ×2 `L × (alto_i − 20)`; frente y contrafrente caja ×2 `(caja_ext − 2e) × (alto_i − 20)`; fondo cajón 5,5 `(caja_ext − 2e + 8) × (L − 2e + 8)`. Componentes de caja sin canto. En bajo mesada: `ancho_interior = W − 2e`, `profundidad_util = D − espesor_fondo − margen_corredera` (o `D − margen` sin fondo), `ancho_frente = W − 2`.

- [ ] **Step 1: Tests que fallan**

```python
def test_modulo_600_tres_cajones_telescopica(cat):
    espec = EspecBajoMesada(tipo="bajo_mesada", ancho_total=600, alto_total=900, profundidad=600,
        material_cuerpo="BL", material_frentes="BL",
        modulos=[ModuloBajo(ancho=600, frente="cajones", alturas_cajones=[298, 298, 198], corredera="TEL-GEN")])
    ps = generar_bajo_mesada(espec, cargar_metodo("bajo_mesada"), {"TEL-GEN": cat.obtener_herraje("TEL-GEN")})
    dims = sorted((p.designacion, p.cantidad, p.largo_final, p.ancho_final) for p in ps if "cajón" in p.designacion)
    assert ("frente cajón", 2, 598, 298) in dims and ("frente cajón", 1, 598, 198) in dims
    assert ("lateral cajón", 4, 550, 278) in dims and ("lateral cajón", 2, 550, 178) in dims
    assert ("frente interior cajón", 4, 502, 278) in dims          # frente + contrafrente
    assert ("fondo cajón", 3, 510, 522) in dims

def test_ancho_caja_segun_corredera(cat):
    assert ancho_caja_exterior(564, cat.obtener_herraje("TEL-GEN")) == 538
    assert ancho_caja_exterior(564, cat.obtener_herraje("HET-QUADRO-V6")) == 543
    assert ancho_caja_exterior(564, cat.obtener_herraje("HAF-MATRIX-S")) == 489   # ejemplo Häfele 8.31

def test_corredera_no_entra(cat):
    with pytest.raises(DisenoInvalido) as e:
        elegir_largo_corredera(240, cat.obtener_herraje("TEL-GEN"))
    assert e.value.problemas[0].codigo == "corredera_no_entra"
```

- [ ] **Step 2:** → FAIL. **Step 3:** Implementar. **Step 4:** → PASS (incluye T3).
- [ ] **Step 5:** Commit `feat: cajones con regla por modelo de corredera` + push.

### Tarea 5: Gola de melamina y vanitory

**Files:**
- Modify: `src/despiece/bajo_mesada.py`
- Create: `src/skills/vanitory/metodo.yaml` (`ancho_max_modulo_mm: 1200`, resto heredado)
- Test: `tests/despiece/test_gola_vanitory.py`

**Interfaces:**
- Consumes: `generar_bajo_mesada` (T3), `generar_cajones` (T4).
- Reglas `tirador="gola_melamina"`: el frente superior (puerta o primer cajón) se acorta `gola_hueco_mm` (62); se agregan `gola horizontal` `(W−2e) × 50` y `gola vertical` `(W−2e) × 62`, sin canto; **no** se genera `travesaño frontal`. Vanitory = mismo generador con `tipo="vanitory"` y `cargar_metodo("vanitory")`.

- [ ] **Step 1: Tests que fallan**

```python
def test_gola_melamina_acorta_puerta_y_reemplaza_travesano():
    espec = EspecBajoMesada(tipo="bajo_mesada", ancho_total=800, alto_total=900, profundidad=600,
        material_cuerpo="BL", material_frentes="BL", tirador="gola_melamina",
        modulos=[ModuloBajo(ancho=800, frente="puertas", n_puertas=2, bisagra="BIS-35-SUP")])
    ps = {p.designacion: p for p in generar_bajo_mesada(espec, cargar_metodo("bajo_mesada"), {})}
    assert (ps["puerta"].largo_final, ps["puerta"].ancho_final) == (736, 398)
    assert (ps["gola vertical"].largo_final, ps["gola vertical"].ancho_final) == (764, 62)
    assert (ps["gola horizontal"].largo_final, ps["gola horizontal"].ancho_final) == (764, 50)
    assert "travesaño frontal" not in ps

def test_vanitory_admite_modulo_de_1200(cat):
    espec = EspecBajoMesada(tipo="vanitory", ancho_total=1200, alto_total=900, profundidad=450,
        material_cuerpo="BL", material_frentes="BL", tirador="gola_melamina",
        modulos=[ModuloBajo(ancho=1200, frente="cajones", alturas_cajones=[280], corredera="TEL-GEN")])
    ps = {p.designacion: p for p in generar_bajo_mesada(espec, cargar_metodo("vanitory"), {"TEL-GEN": cat.obtener_herraje("TEL-GEN")})}
    assert ps["frente cajón"].largo_final == 1198 and ps["frente cajón"].ancho_final == 218   # 280 − 62
```

- [ ] **Step 2:** → FAIL. **Step 3:** Implementar. **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat: gola de melamina y vanitory` + push.

### Tarea 6: Placard

**Files:**
- Create: `src/despiece/placard.py`, `src/skills/placard/metodo.yaml`
- Modify: `src/despiece/especs.py` (`EspecPlacard`, `CuerpoPlacard`)
- Test: `tests/despiece/test_placard.py`

**Interfaces:**
- Consumes: `Metodo`, `generar_cajones` (T4), `Herraje.regla_corrediza` (T2).
- Produces: `CuerpoPlacard(estantes: int = 0, barral: bool = False, alturas_cajones: list[Medida] = [], corredera: str | None = None)`; `EspecPlacard(tipo: Literal["placard"], ancho_total, alto_total, profundidad: Medida, puertas: Literal["corredizas","batientes"], n_hojas: int, kit_corrediza: str | None = None, bisagra: str | None = None, baulera: bool = True, piso: bool = False, cuerpos: list[CuerpoPlacard] = [], material_cuerpo: str, material_frentes: str)`; `cantidad_cuerpos(ancho_total: float, metodo: Metodo) -> int` = `ceil((W − e) / (luz_max + e))`; `generar_placard(espec: EspecPlacard, metodo: Metodo, herrajes: dict[str, Herraje]) -> list[Pieza]`. Si `cuerpos` está vacío se generan cuerpos sin contenido; si su largo no coincide con `cantidad_cuerpos` → `DisenoInvalido("cuerpos_no_coinciden")`.
- Reglas (`e`, `D_int = D − 80` si corredizas, si no `D`; `luz = (W − 2e − (n−1)e)/n`): con baulera: tapa superior `W × D` canto l1 y laterales `(H − e) × D`; sin baulera: laterales `H × D` y techo `(W−2e) × D` entre laterales. Divisores `n−1` de `(H − e − (piso? e : 0)) × D_int` canto l1. Piso de baulera por cuerpo `luz × D_int` canto l1. Piso inferior opcional igual. Estantes `luz × D_int` canto l1. Cajones internos: `generar_cajones(ancho_interior=luz, profundidad_util=D_int − margen, ancho_frente=luz − 4, ...)`. Corredizas: `n_hojas` de `((W − 2e) + (n−1)·solape)/n × (H − e − descuento_alto)` 4 cantos. Batientes: `n_hojas` de `((W − 2 − 2(n−1))/n) × (H − 2)` 4 cantos.

- [ ] **Step 1: Tests que fallan** (reproduce `Placares habitaciones consolidado.xlsx`)

```python
def test_placard_1800_corredizas_con_baulera(cat):
    espec = EspecPlacard(tipo="placard", ancho_total=1800, alto_total=2600, profundidad=560,
        puertas="corredizas", n_hojas=2, kit_corrediza="KIT-CORR-GEN", material_cuerpo="BL", material_frentes="BL",
        cuerpos=[CuerpoPlacard(estantes=3), CuerpoPlacard(barral=True, alturas_cajones=[150, 150], corredera="TEL-GEN")])
    h = {c: cat.obtener_herraje(c) for c in ("KIT-CORR-GEN", "TEL-GEN")}
    ps = {p.designacion: p for p in generar_placard(espec, cargar_metodo("placard"), h)}
    def m(n): p = ps[n]; return (p.cantidad, p.largo_final, p.ancho_final)
    assert m("tapa superior") == (1, 1800, 560)
    assert m("lateral") == (2, 2582, 560)
    assert m("divisor") == (1, 2582, 480)
    assert m("piso baulera") == (2, 873, 480)
    assert m("estante") == (3, 873, 480)
    assert m("hoja corrediza") == (2, 899.5, 2552)
    assert ps["lateral cajón"].largo_final == 450          # profundidad útil 470 → corredera 450

def test_cantidad_de_cuerpos():
    assert cantidad_cuerpos(1800, Metodo()) == 2 and cantidad_cuerpos(900, Metodo()) == 1
```

- [ ] **Step 2:** → FAIL. **Step 3:** Implementar. **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat: despiece de placard (corredizas y batientes)` + push.

### Tarea 7: Validación de factibilidad

**Files:**
- Create: `src/despiece/validacion.py`
- Test: `tests/despiece/test_validacion.py`

**Interfaces:**
- Consumes: especs (T3, T6), `Metodo`, `elegir_largo_corredera` (T4).
- Produces: `validar(espec: EspecBajoMesada | EspecPlacard, metodo: Metodo, herrajes: dict[str, Herraje]) -> list[Problema]`. Errores: `anchos_no_suman` (mensaje con la diferencia en mm y sugerencia de relleno), `modulo_muy_ancho`, `frentes_exceden_alto` (Σ alturas + 2·n > H, restando gola si aplica), `corredera_no_entra`, `herraje_faltante` (código ausente en `herrajes`), `puertas_sin_cantidad`. Advertencias: `poco_profundo_para_colgar` (placard con barral y D < 580), `puerta_batiente_ancha` (> 600), `estante_largo` (luz > 900).

- [ ] **Step 1: Tests que fallan**

```python
def test_anchos_que_no_suman_dicen_la_diferencia():
    espec = EspecBajoMesada(tipo="bajo_mesada", ancho_total=1800, alto_total=900, profundidad=600,
        material_cuerpo="BL", material_frentes="BL",
        modulos=[ModuloBajo(ancho=900, frente="puertas", n_puertas=2), ModuloBajo(ancho=800, frente="puertas", n_puertas=2)])
    p = [x for x in validar(espec, cargar_metodo("bajo_mesada"), {}) if x.codigo == "anchos_no_suman"][0]
    assert p.severidad == "error" and "100 mm" in p.mensaje
```
Más un test por cada código listado (módulo 950; frentes 400+400 en H 800; profundidad 240 con `TEL-GEN`; placard D 550 con barral → advertencia; puerta batiente 650 → advertencia).

- [ ] **Step 2:** → FAIL. **Step 3:** Implementar. **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat: validación de factibilidad con errores y advertencias` + push.

### Tarea 8: Lista de herrajes

**Files:**
- Create: `src/despiece/herrajes.py`
- Test: `tests/despiece/test_herrajes.py`

**Interfaces:**
- Produces: `bisagras_por_puerta(alto: float) -> int` (≤ 900: 2; ≤ 1600: 3; ≤ 2000: 4; mayor: 5); `listar_herrajes(espec, metodo: Metodo, herrajes: dict[str, Herraje]) -> list[ItemHerraje]`: 1 `par` de corredera por cajón (descripción incluye el largo elegido), bisagras por puerta batiente, gola aluminio en `barra` = `ceil(Σ anchos módulos / largo_barra)`, 1 `u` de kit corrediza por placard, barral en `m` = Σ luces de cuerpos con barral / 1000. Ítems iguales se agrupan.

- [ ] **Step 1: Tests que fallan**

```python
def test_bisagras_por_altura():
    assert [bisagras_por_puerta(h) for h in (798, 1200, 1900, 2580)] == [2, 3, 4, 5]

def test_bajo_mesada_dos_puertas_y_tres_cajones(cat): ...
    # módulos de T3 (2 puertas) + T4 (3 cajones): BIS-35-SUP cantidad 4 u; TEL-GEN cantidad 3 par, "550" en descripción
```

- [ ] **Step 2:** → FAIL. **Step 3:** Implementar. **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat: lista de herrajes` + push.

### Tarea 9: Optimizador de corte (guillotina con veta)

**Files:**
- Create: `src/optimizador/guillotina.py`
- Test: `tests/optimizador/test_guillotina.py`

**Interfaces:**
- Consumes: `Pieza` (T1), `Placa` (T2).
- Produces: `Ubicacion(designacion: str, x: float, y: float, largo: float, ancho: float, rotada: bool)`; `PlacaUsada(material: str, numero: int, largo: float, ancho: float, ubicaciones: list[Ubicacion], aprovechamiento: float)`; `ResultadoCorte(placas: list[PlacaUsada], placas_por_material: dict[str, int], aprovechamiento_global: float)`; `PiezaNoEntraError(DisenoInvalido)`; `optimizar(piezas: list[Pieza], placas: dict[str, Placa], descuento_canto_mm: float = 2, kerf_mm: float = 4, refilado_mm: float = 10) -> ResultadoCorte`.
- Algoritmo: se ubican **medidas de corte**. Por material: expandir cantidades; ordenar por área desc (desempate: lado mayor); área útil = placa − 2·refilado por lado. Cada placa abierta mantiene rectángulos libres; para cada pieza elegir el rectángulo libre con menor sobrante de área (*best area fit*) entre placas abiertas; orientaciones: si `placa.tiene_veta and pieza.veta` sólo `largo` paralelo al largo de la placa, si no ambas. Al ubicar, partir el rectángulo libre en guillotina por el eje más corto, sumando `kerf` a las medidas ocupadas. Si no entra en ninguna, abrir placa nueva; si no entra en una vacía → `PiezaNoEntraError` con la pieza y sus medidas.

- [ ] **Step 1: Tests que fallan**

```python
def pz(n, l, a, veta=False, q=1): return Pieza(designacion=n, cantidad=q, largo_final=l, ancho_final=a, espesor=18, material="M", veta=veta)
def placa(veta=False): return {"M": Placa(codigo="M", proveedor="F", nombre="M", linea="", textura="", espesor=18, largo=2750, ancho=1830, tiene_veta=veta, familia="liso", tono="claro", fuente="t")}

def test_cuatro_piezas_entran_en_una_placa():
    assert optimizar([pz("a", 1360, 900, q=4)], placa()).placas_por_material == {"M": 1}

def test_quinta_pieza_abre_otra_placa():
    assert optimizar([pz("a", 1360, 900, q=5)], placa()).placas_por_material == {"M": 2}

def test_sin_solapes_y_dentro_de_la_placa():
    r = optimizar([pz(f"p{i}", 200 + 37 * i, 150 + 23 * i) for i in range(30)], placa())
    # para cada placa: todas las ubicaciones dentro de [10, 2740]×[10, 1820] y sin intersección entre pares

def test_veta_no_rota():
    r = optimizar([pz("v", 1000, 1700, veta=True)], placa(veta=True))
    assert not r.placas[0].ubicaciones[0].rotada

def test_pieza_que_solo_entra_rotada():
    with pytest.raises(PiezaNoEntraError):
        optimizar([pz("v", 1700, 2100, veta=True)], placa(veta=True))     # ancho 2100 > 1810 útil
    assert optimizar([pz("v", 1700, 2100)], placa(veta=True)).placas_por_material == {"M": 1}   # rotada sí entra

def test_pieza_mas_grande_que_la_placa():                     # Review Focus 2
    with pytest.raises(PiezaNoEntraError) as e:
        optimizar([pz("lateral", 2800, 500)], placa())
    assert "lateral" in str(e.value)

def test_cota_inferior_por_area():
    piezas = [pz(f"p{i}", 600, 400, q=3) for i in range(10)]
    assert optimizar(piezas, placa()).placas_por_material["M"] >= math.ceil(30 * 600 * 400 / (2730 * 1810))
```

- [ ] **Step 2:** → FAIL. **Step 3:** Implementar. **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat: optimizador de corte guillotina con veta` + push.

### Tarea 10: Exportación (planilla, herrajes, resumen, plano)

**Files:**
- Create: `src/tools/exportar.py`
- Test: `tests/tools/test_exportar.py`

**Interfaces:**
- Consumes: `Pieza`, `ItemHerraje`, `ResultadoCorte`, `PlacaUsada`.
- Produces: `CABECERA_PLANILLA = "No.;Designación;Cantidad;Largo final;Ancho final;Largo corte;Ancho corte;Espesor;Material;Canto L1;Canto L2;Canto A1;Canto A2;Veta"`; `exportar_planilla_csv(piezas: list[Pieza], descuento_canto_mm: float) -> str` (separador `;`, decimales con coma, cantos `sí`/vacío); `exportar_herrajes_csv(items: list[ItemHerraje]) -> str`; `resumen_materiales(piezas: list[Pieza], resultado: ResultadoCorte) -> dict` con `placas_por_material` y `metros_canto` (Σ por pieza con canto: `largo_final` por cada l1/l2 + `ancho_final` por cada a1/a2, × cantidad, / 1000, redondeo 2 decimales); `plano_svg(placa: PlacaUsada) -> str` (rectángulos con designación y medidas).
- Decisión: CSV (abre en Excel); XLSX fuera de alcance.

- [ ] **Step 1: Tests que fallan**

```python
def test_fila_de_puerta():
    csv = exportar_planilla_csv([Pieza(designacion="puerta", cantidad=2, largo_final=798, ancho_final=398, espesor=18,
        material="BL", canto_l1=True, canto_l2=True, canto_a1=True, canto_a2=True)], 2)
    cab, fila = csv.splitlines()[:2]
    assert cab == CABECERA_PLANILLA and fila.startswith("1;puerta;2;798;398;794;394;18;BL;sí;sí;sí;sí;")

def test_metros_de_canto():
    p = Pieza(designacion="puerta", cantidad=2, largo_final=798, ancho_final=398, espesor=18, material="BL",
              canto_l1=True, canto_l2=True, canto_a1=True, canto_a2=True)
    assert resumen_materiales([p], ResultadoCorte(placas=[], placas_por_material={}, aprovechamiento_global=0))["metros_canto"] == 4.78   # 2 × (2·798 + 2·398) / 1000

def test_plano_svg_contiene_cada_pieza(): ...   # una <rect> por Ubicacion y su designación como texto
```

- [ ] **Step 2:** → FAIL. **Step 3:** Implementar. **Step 4:** → PASS; `pytest` completo → PASS.
- [ ] **Step 5:** Commit `feat: exportación de planilla, herrajes, resumen y plano` + push. **Fin Fase 1.**

---

## Fase 2 — Agente

### Tarea 11: Servidor MCP del catálogo y cliente

**Files:**
- Create: `mcp_catalogo/__init__.py`, `mcp_catalogo/server.py`, `src/tools/catalogo_mcp.py`
- Test: `tests/mcp/test_server.py`, `tests/mcp/test_cliente_integracion.py` (marker `integration`)

**Interfaces:**
- Consumes: `CatalogoLocal` (T2).
- Produces (server, patrón `03_server_v2.py`): `MCPServer("catalogo-muebles")` con tools `buscar_placas(texto: str | None = None, tiene_veta: bool | None = None, espesor: float | None = None, familia: str | None = None) -> list[dict]`, `obtener_placa(codigo: str) -> dict`, `buscar_herrajes(tipo: str, marca: str | None = None) -> list[dict]`, `obtener_herraje(codigo: str) -> dict`, `listar_cantos(color: str | None = None) -> list[dict]`; código inexistente → error MCP con mensaje en español. `python -m mcp_catalogo.server` sirve `streamable-http` en `MCP_HOST`/`MCP_PORT` (default `127.0.0.1:8001`).
- Produces (cliente): `Protocol CatalogoAsync` con `async obtener_placa(codigo) -> Placa`, `async buscar_placas(**filtros) -> list[Placa]`, `async obtener_herraje(codigo) -> Herraje`, `async buscar_herrajes(tipo, marca=None) -> list[Herraje]`; `CatalogoMCP(url: str)` (usa `mcp.Client`, `call_tool`, parsea `content[0].text` JSON, `is_error` → `CatalogoError`); `CatalogoLocalAsync(local: CatalogoLocal)` para tests.

- [ ] **Step 1:** Tests que fallan: las funciones de tool llamadas directo devuelven dicts validables como `Placa`/`Herraje`; `obtener_herraje("NO-EXISTE")` produce error. Integración: fixture que levanta `python -m mcp_catalogo.server` en un puerto libre (subprocess, espera a que responda) y `await CatalogoMCP(url).obtener_placa("233IMPMDP18")` devuelve `largo == 2750`.
- [ ] **Step 2:** → FAIL. **Step 3:** Implementar. **Step 4:** `pytest tests/mcp -v -m "integration or not integration"` → PASS.
- [ ] **Step 5:** Commit `feat: servidor MCP del catálogo y cliente` + push.

### Tarea 12: Skills de muebles y sugerencia de colores

**Files:**
- Create: `src/skills/{bajo-mesada,placard,vanitory,combinacion-colores}/skill.yaml`, `instructions.md`, `examples.json`, `resources/opciones.md` (las de mueble), `src/skills/combinacion-colores/resources/reglas_color.yaml`
- Create: `src/agents/skills.py`, `src/tools/colores.py`
- Test: `tests/agents/test_skills.py`, `tests/tools/test_colores.py`

**Interfaces:**
- Produces: `SKILLS = {"bajo_mesada": "bajo-mesada", "placard": "placard", "vanitory": "vanitory", "colores": "combinacion-colores"}`; `LoadedSkill(name, version, instructions, resources: dict[str, str], examples: list, allowed_tools: list[str])` con `context() -> str`; `available_skills() -> list[dict]`; `load_skill(clave: str) -> LoadedSkill` (port de `agente_c13/app/skills.py`, con `_safe_path`).
- Contenido de cada skill de mueble: `instructions.md` = orden de preguntas, una por vez, en lenguaje llano, con el valor por defecto propuesto y por qué importa (tomado de la base de conocimiento §9); `resources/opciones.md` = glosario llano (p. ej. "corredera telescópica: el cajón sale entero, se ven los rieles"); `allowed_tools` = `seleccionar_mueble, buscar_catalogo, validar_diseno, calcular_despiece, listar_herrajes, sugerir_colores`.
- Produces: `Combinacion(cuerpo: str, frentes: str, motivo: str)`; `sugerir_colores(ambiente: str, estilo: str, placas: list[Placa], max_resultados: int = 3) -> list[Combinacion]` (filtra con `reglas_color.yaml`: ambiente → estilo → `{cuerpo: {familia, tono}, frentes: {familia, tono}, motivo}`; ambientes `cocina, baño, dormitorio`; estilos `nordico, moderno, calido, clasico`; si no hay regla → `[]`).

- [ ] **Step 1: Tests que fallan**

```python
def test_skill_bajo_mesada_permite_calcular_despiece():
    assert "calcular_despiece" in load_skill("bajo_mesada").allowed_tools

def test_skill_desconocida():
    with pytest.raises(KeyError):
        load_skill("../../secretos")

def test_colores_nordico_en_cocina_son_productos_reales(cat):
    placas = cat.buscar_placas()
    res = sugerir_colores("cocina", "nordico", placas)
    codigos = {p.codigo for p in placas}
    assert res and all(c.cuerpo in codigos and c.frentes in codigos for c in res)
    assert all(cat.obtener_placa(c.cuerpo).tono == "claro" for c in res)
```

- [ ] **Step 2:** → FAIL. **Step 3:** Implementar. **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat: skills de muebles y sugerencia de colores` + push.

### Tarea 13: Tools del agente y registro

**Files:**
- Create: `src/tools/contratos.py`, `src/tools/registro.py`
- Test: `tests/tools/test_registro.py`

**Interfaces:**
- Consumes: T3–T10, `CatalogoAsync` (T11), `sugerir_colores` (T12).
- Produces: `ResultadoTool(ok: bool, datos: dict | list | None = None, error: str | None = None)`; `ToolSpec(name, description, schema: type[BaseModel], handler: Callable[..., Awaitable[Any]])`; `ToolRegistry` con `register`, `describe(names) -> list[dict]`, `async execute(name, args: dict, allowed: list[str]) -> ResultadoTool` (tool no permitida o inexistente → `ResultadoTool(ok=False, error=...)`, **no** excepción; `ValidationError`, `DisenoInvalido`, `CatalogoError` → `ok=False` con mensaje legible); `crear_registro(catalogo: CatalogoAsync) -> ToolRegistry` con: `seleccionar_mueble(tipo)`, `buscar_catalogo(tipo: Literal["placas","herrajes","cantos"], filtros: dict)`, `validar_diseno(espec: dict)`, `calcular_despiece(espec: dict)` → `{"piezas": [...], "herrajes": [...]}`, `listar_herrajes(espec: dict)`, `sugerir_colores(ambiente, estilo)`, `optimizar_corte(piezas: list[dict])`, `exportar_planilla(piezas: list[dict])`. Los handlers resuelven códigos de herrajes/placas desde el catálogo antes de llamar al motor.

- [ ] **Step 1: Tests que fallan** (con `CatalogoLocalAsync`): `calcular_despiece` del módulo de T3 devuelve 8 tipos de pieza; `execute("borrar_todo", {}, allowed=[...])` → `ok=False`; `calcular_despiece` con `ancho="abc"` → `ok=False` y error que menciona `ancho`; espec con profundidad 240 y cajones → `ok=False` con texto de `corredera_no_entra`.
- [ ] **Step 2:** → FAIL. **Step 3:** Implementar. **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat: tools del agente con contratos y registro` + push.

### Tarea 14: Adaptador LLM y trazas

**Files:**
- Create: `src/agents/llm.py`, `src/observabilidad/trazas.py`
- Test: `tests/agents/test_llm.py`, `tests/observabilidad/test_trazas.py`

**Interfaces:**
- Produces: `Protocol LLM: async decidir(instrucciones: str, payload: dict, schema: type[T]) -> T`; `GeminiLLM` y `AnthropicLLM` (port de las ramas de `agente_c13/app/llm.py`, modelos por env); `FakeLLM(respuestas: list[BaseModel | Exception])` (devuelve en orden, registra `llamadas`); `crear_llm_desde_env() -> LLM`; `async decidir_con_reintento(llm, instrucciones, payload, schema) -> T` (1 reintento ante `ValidationError`/JSON inválido; luego `LLMError`).
- Produces: `Trazador(directorio: Path)` con `registrar(evento: str, **datos) -> None` (JSONL `traces/YYYY-MM-DD.jsonl`, campos `ts`, `run_id`, `evento` + datos) y `leer(fecha: date) -> list[dict]`; `run_id` vía `contextvars`. Los LLM reales registran `llm_called` con `latency_ms`, `input_tokens`, `output_tokens`, `modelo`.

- [ ] **Step 1: Tests que fallan:** `decidir_con_reintento` con `FakeLLM([ValidationError…, respuesta_ok])` devuelve `respuesta_ok` y hace 2 llamadas; con dos errores lanza `LLMError` (Review Focus 5); `Trazador.registrar("tool", nombre="x", ms=3)` escribe una línea JSON con `evento == "tool"`.
- [ ] **Step 2:** → FAIL. **Step 3:** Implementar. **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat: adaptador LLM con reintento y trazas JSONL` + push.

### Tarea 15: Grafo del agente con HITL y memoria

**Files:**
- Create: `src/agents/acciones.py`, `src/agents/estado.py`, `src/agents/grafo.py`, `src/memory/proyectos.py`
- Test: `tests/agents/test_grafo.py`, `tests/memory/test_proyectos.py`

**Interfaces:**
- Consumes: `LLM`, `decidir_con_reintento` (T14), `ToolRegistry` (T13), `load_skill` (T12), `Trazador`.
- Produces: `AccionAgente(accion: Literal["preguntar","usar_tool","proponer_revision"], mensaje: str = "", tool: str | None = None, args: dict = {})`; `DisenoState(TypedDict)`: `mensajes: Annotated[list[dict], operator.add]`, `tipo: str | None`, `espec: dict | None`, `despiece: dict | None`, `resultado_corte: dict | None`, `planilla_csv: str | None`, `estado: Literal["conversando","esperando_aprobacion","finalizado","descartado"]`, `pasos: int`.
- Produces: `MAX_PASOS = 8`; `construir_grafo(llm: LLM, registro: ToolRegistry, checkpointer) -> CompiledStateGraph` con nodos:
  - `agente`: arma instrucciones = prompt base + `load_skill(tipo).context()` (si hay tipo) + `registro.describe(allowed)`; payload = últimos mensajes + espec/despiece actuales. Bucle hasta `MAX_PASOS`: `usar_tool` → ejecuta, agrega resultado como mensaje `rol="tool"`, actualiza `tipo`/`espec`/`despiece` según la tool, sigue; `preguntar` → agrega mensaje del asistente, `estado="conversando"`, fin del turno; `proponer_revision` sin `despiece` → se trata como error de tool y sigue; con despiece → `revision`. Al superar `MAX_PASOS` → mensaje "No pude completar este paso; ¿me lo repetís con más detalle?" y fin del turno. `LLMError` → mismo mensaje, sin romper.
  - `revision`: `decision = interrupt({"resumen": ...})` (piezas agrupadas, herrajes, placas elegidas); `decision = {"decision": "aprobar"|"modificar"|"rechazar", "comentario": str}`. `aprobar` → `finalizar`; `modificar` → agrega comentario como mensaje del usuario y vuelve a `agente` (espec intacta); `rechazar` → `estado="descartado"`.
  - `finalizar`: `optimizar_corte` + `exportar_planilla` → `estado="finalizado"`.
- Produces: `ProyectosRepo(ruta_db: Path)` con `crear(nombre: str) -> str` (uuid), `actualizar(id, estado: str, resumen: dict | None)`, `obtener(id) -> dict | None`, `listar() -> list[dict]`.

- [ ] **Step 1: Tests que fallan** (FakeLLM + `CatalogoLocalAsync` + `InMemorySaver`, salvo el de persistencia):
  - turno que pregunta → `estado == "conversando"` y último mensaje del asistente;
  - guion `seleccionar_mueble → calcular_despiece → proponer_revision` → el grafo queda interrumpido con `resumen` que incluye `"puerta"`; `Command(resume={"decision": "aprobar", "comentario": ""})` → `estado == "finalizado"`, `planilla_csv` empieza con `CABECERA_PLANILLA`;
  - `modificar` con comentario "mejor 3 cajones" → vuelve a `agente`, `espec` igual a la anterior y el comentario está en `mensajes`;
  - `rechazar` → `estado == "descartado"`;
  - tool inexistente → mensaje `rol="tool"` con error y el turno termina con la siguiente acción `preguntar` (Review Focus 5);
  - 9 acciones `usar_tool` seguidas → mensaje de "No pude completar";
  - **persistencia** (Review Focus 4): `AsyncSqliteSaver` sobre archivo temporal, interrumpir, construir un grafo nuevo con el mismo archivo y `thread_id`, reanudar con `aprobar` → `finalizado`;
  - `ProyectosRepo`: crear → obtener → actualizar → listar.
- [ ] **Step 2:** → FAIL. **Step 3:** Implementar. **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat: grafo LangGraph con HITL, checkpointer SQLite y proyectos` + push.

### Tarea 16: API FastAPI

**Files:**
- Create: `src/agents/servicio.py`, `app/__init__.py`, `app/api.py`
- Test: `tests/app/test_api.py`

**Interfaces:**
- Consumes: `construir_grafo`, `ProyectosRepo`, `crear_registro`, `crear_llm_desde_env`, `CatalogoMCP`.
- Produces: `RespuestaChat(proyecto_id: str, respuesta: str, estado: str, resumen: dict | None = None)`; `ServicioDiseno(grafo, repo)` con `async chatear(proyecto_id: str | None, mensaje: str) -> RespuestaChat` (crea proyecto si `None`; `thread_id = proyecto_id`), `async decidir(proyecto_id: str, decision: str, comentario: str = "") -> RespuestaChat`, `planilla(proyecto_id) -> str | None`.
- Endpoints: `POST /api/chat {proyecto_id?, mensaje}`; `POST /api/proyectos/{id}/aprobacion {decision, comentario}` (409 si no está esperando aprobación); `GET /api/proyectos/{id}` (404 si no existe); `GET /api/proyectos/{id}/planilla.csv` (`text/csv`, 404 si no finalizado); `GET /api/proyectos`. Dependencia `get_servicio()` sobreescribible en tests.

- [ ] **Step 1:** Tests con `TestClient` y servicio con `FakeLLM`: chat crea proyecto y devuelve `estado`; flujo hasta `esperando_aprobacion` → aprobar → planilla descargable; aprobar dos veces → 409; proyecto inexistente → 404.
- [ ] **Step 2:** → FAIL. **Step 3:** Implementar. **Step 4:** → PASS. Prueba manual: `python -m mcp_catalogo.server` + `uvicorn app.api:app --port 8000` + `curl -X POST localhost:8000/api/chat -H "Content-Type: application/json" -d "{\"mensaje\":\"quiero un bajo mesada de 1,80 m\"}"` responde con una pregunta (requiere `GEMINI_API_KEY`).
- [ ] **Step 5:** Commit `feat: API FastAPI del agente` + push.

### Tarea 17: Interfaz Streamlit

**Files:**
- Create: `app/cliente_api.py`, `app/ui.py`
- Test: `tests/app/test_ui.py`

**Interfaces:**
- Consumes: endpoints de T16.
- Produces: `enviar_mensaje(proyecto_id: str | None, mensaje: str) -> dict`, `enviar_decision(proyecto_id, decision, comentario) -> dict`, `descargar_planilla(proyecto_id) -> bytes` (httpx, `API_URL`). `app/ui.py`: título "Diseñá tu mueble", `st.chat_input`, historial en `st.session_state`; panel lateral con resumen (tabla de piezas, herrajes, placas); si `estado == "esperando_aprobacion"`: botones **Aprobar / Modificar / Rechazar** + campo de comentario; si `finalizado`: `st.download_button` de la planilla y planos SVG.

- [ ] **Step 1:** Test con `streamlit.testing.v1.AppTest.from_file("app/ui.py")` y `cliente_api` parcheado: renderiza el título y el chat; con respuesta simulada `esperando_aprobacion` aparecen los 3 botones.
- [ ] **Step 2:** → FAIL. **Step 3:** Implementar. **Step 4:** → PASS. Prueba manual: `streamlit run app/ui.py` recorre el flujo del módulo de T3 de punta a punta.
- [ ] **Step 5:** Commit `feat: interfaz Streamlit` + push. **Fin Fase 2.**

---

## Fase 3 — Calidad y entrega

### Tarea 18: Dataset de evaluación, métricas y resultados

**Files:**
- Create: `evals/__init__.py`, `evals/metricas.py`, `evals/run_eval.py`, `evals/dataset/casos_despiece.json`, `evals/dataset/conversaciones.json`
- Test: `tests/evals/test_metricas.py`

**Interfaces:**
- Consumes: generadores (T3–T6), `optimizar` (T9), `ServicioDiseno` (T16).
- Produces: `comparar_piezas(obtenidas: list[Pieza], esperadas: list[dict], tolerancia_mm: float = 1) -> dict` con `exactitud_piezas` (fracción de esperadas con designación, cantidad y medidas dentro de tolerancia), `exactitud_cantos`, `faltantes`, `sobrantes`; `python -m evals.run_eval --modo {despiece,conversacion,todo} --llm {fake,real}` escribe `evals/resultados/<fecha>_<modo>.json` y `evals/resultados/resumen.md` con: exactitud de piezas y cantos, placas vs. cota por área, *task success* (llega a `finalizado` con la espec esperada), turnos promedio, latencia p50/p95, tokens y costo estimado (`PRECIO_*_USD_MTOK`), errores de tools (desde trazas).

- [ ] **Step 1: Casos golden.** Reconstruir 4–6 entradas desde `data/referencias/` (módulos de la cocina, placard 1800 × 2600 × 560, vanitory) y calcular su despiece esperado con las reglas confirmadas (descuento 2 mm, fondo 5,5). **Pausa: mostrar al usuario cada entrada reconstruida y su esperado, y no seguir hasta que los confirme.** Completar ~10 casos sintéticos (anchos 300–900, puertas/cajones, gola, corredizas/batientes, telescópica/oculta) hasta ≥ 15.
- [ ] **Step 2:** `conversaciones.json`: ≥ 8 guiones (mensajes del usuario por turno, decisión final y campos esperados de la espec), incluido uno con medidas en cm y uno con "modificar".
- [ ] **Step 3: Tests que fallan:** `comparar_piezas` idénticas → 1.0; una medida a 2 mm → `exactitud_piezas < 1` y la pieza en `faltantes`; `run_eval --modo despiece --llm fake` sobre 2 casos genera el JSON con las claves listadas.
- [ ] **Step 4:** → FAIL. **Step 5:** Implementar. **Step 6:** → PASS. Correr `python -m evals.run_eval --modo todo --llm real` y versionar `resumen.md`.
- [ ] **Step 7:** Commit `feat: dataset de evaluación, métricas y resultados` + push.

### Tarea 19: Docker, README y release

**Files:**
- Create: `Dockerfile`, `docker-compose.yml`, `README.md`
- Modify: `docs/arquitectura/cronograma.html` + `.svg` (fechas reales), diagrama de arquitectura si cambió

**Interfaces:**
- `Dockerfile`: `python:3.12-slim`, instala `requirements.txt`, copia el repo. `docker-compose.yml`: servicios `mcp` (`python -m mcp_catalogo.server`, 8001), `api` (`uvicorn app.api:app --host 0.0.0.0 --port 8000`, `MCP_CATALOGO_URL=http://mcp:8001/mcp`, volumen `./data`), `ui` (`streamlit run app/ui.py --server.port 8501`, `API_URL=http://api:8000`); todos con `env_file: .env`.
- `README.md` con las **13 secciones obligatorias** de las pautas (nombre, integrantes, problema, usuario, descripción, arquitectura con `docs/arquitectura/arquitectura.svg`, decisiones técnicas —agente único, Gemini, sin RAG (skills + catálogo alcanzan), SQLite, HITL antes de optimizar—, instalación, configuración (`.env.example` explicado), ejecución (comando exacto local y Docker), uso (recorrido del módulo de T3), evaluación (tabla de `evals/resultados/resumen.md`), limitaciones (no-objetivos del spec)).

- [ ] **Step 1:** Escribir Dockerfile y compose. Si Docker está instalado: `docker compose up --build` y abrir `http://localhost:8501`. Si no: documentar la guía paso a paso local y verificarla desde un clon limpio (`git clone` en carpeta temporal → venv → `pytest` → levantar los 3 procesos).
- [ ] **Step 2:** README + diagramas actualizados (regenerar SVG con `export_svg.py --system-fonts` y validar con `self_check.py`/`verify_geometry.py` de diagram-design).
- [ ] **Step 3:** Checklist de las pautas (sección "Checklist de Verificación") completo; `pytest` → PASS.
- [ ] **Step 4:** Commit `docs: README, Docker y diagramas finales` + push; `git tag v1.0-tfi && git push origin v1.0-tfi`.
- [ ] **Step 5:** Preguntar al usuario si el repo pasa a público o se invita a los docentes (`gh repo edit --visibility public` sólo con su confirmación).
