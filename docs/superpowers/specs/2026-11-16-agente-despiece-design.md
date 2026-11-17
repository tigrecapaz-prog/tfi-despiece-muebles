# Diseño — Agente de despiece de muebles de melamina (TFI)

**Fecha:** 2026-11-16 · **Entrega:** 2026-12-14 · **Repositorio destino:** GitHub `tigrecapaz-prog` (nombre de repo a definir; nombre de trabajo `tfi-despiece-muebles`)

Contexto: Trabajo Final Integrador de la *Certificación Profesional en Desarrollador de Agentes de IA* (ITBA, cohorte 2026). Pautas: `material-complementario/resumen de clases .md/programa_pautas_tfi.md`. Arquitectura de referencia del curso: `mi-primer-proyecto/clase13_laboratorio/agente_c13/` (ver `docs/MAPA_CODIGO.md`).

---

## 1. Intención y por qué

Diseñar un mueble de melamina hoy exige un programa (PolyBoard, SketchUp + OpenCutList) lleno de opciones con nomenclatura técnica que una persona común no entiende. Además, el despiece depende de detalles que el usuario no conoce: un cajón con corredera telescópica no tiene el mismo ancho que uno con guía oculta, los cantos sólo van en lo visible y se descuentan del corte, etc.

El agente permite que **cualquier usuario final** describa el espacio y, conversando en lenguaje simple, obtenga:

1. el **despiece** (planilla de corte con cantos),
2. la **optimización de corte** (cuántas placas enteras comprar y cómo se ubican las piezas),
3. la **lista de herrajes** (correderas, bisagras, perfiles),
4. **sugerencias de combinación de colores** según el ambiente, con placas reales del catálogo.

Con eso puede pedir cotización a un proveedor o a un carpintero sin depender de nadie para entender qué necesita.

**Usuario:** persona sin conocimientos de carpintería que quiere un mueble a medida. Secundario: el propio autor (conoce el oficio) para acelerar sus despieces.

## 2. Objetivos, no-objetivos, anti-objetivos

**Objetivos (prototipo)**
- Resolver bien **dos tipos de mueble**: **bajo mesada (cocina)** y **placard / vanitory**.
- Preguntar sólo lo necesario, explicando en lenguaje llano cada opción técnica cuando el usuario debe elegir.
- Despiece correcto según las reglas de la sección 6 y las fórmulas del herraje elegido.
- Optimización de corte real (placas enteras, respetando veta).
- Cumplir los 8 requisitos obligatorios del TFI (sección 9).

**No-objetivos (documentados como trabajo futuro)**
- Precios / cotización. Sólo cantidades de materiales.
- Conectar con proveedores o carpinteros por zona.
- Sugerir colores a partir de una foto del ambiente.
- Alacena, cajonera suelta y otros tipos de mueble (la arquitectura los admite como nuevas skills).
- Integración o automatización de PolyBoard/SketchUp.
- Ingeniería inversa de software comercial (descartada: licencia, riesgo en repo público, tiempo).

**Anti-objetivos (fracaso aunque "funcione")**
- Que el LLM calcule medidas. Toda medida sale de código determinista y testeado.
- Un despiece con medidas plausibles pero erróneas sin advertir al usuario (p. ej., hueco demasiado chico para la corredera elegida).
- Una conversación que obliga al usuario a conocer la nomenclatura técnica.
- Arquitectura ambiciosa incompleta: prima "acotado, estable, bien evaluado".

## 3. Restricciones

- Fecha de entrega: **14/12/2026**. Entrega = repositorio GitHub (sin video).
- Seguir la arquitectura modular del curso: LangGraph (estado, checkpointer, `interrupt`/`Command`), tools con contratos Pydantic y `ToolRegistry`, skills en carpetas con manifiesto, MCP (C13), FastAPI/Streamlit (C14), pytest.
- Sin credenciales reales en el repo; `.env.example`.
- README con las 13 secciones obligatorias; Docker o guía verificable; tag `v1.0-tfi`.

## 4. Enfoques considerados

| Enfoque | Descripción | Trade-off | Decisión |
|---|---|---|---|
| **A. Agente único robusto** | Un agente conversacional (LangGraph) que carga la skill del mueble, decide qué preguntar y qué tool usar; cálculo en tools deterministas; HITL; catálogo vía MCP | Menos puntos de falla, más fácil de evaluar, reutiliza `agente_c13` | **Elegido por el usuario** |
| B. Multiagente | Supervisor + agente diseñador + agente despiece/corte + agente colores | El despiece/corte es matemática pura: un "agente" sólo envolvería funciones. Más coordinación sin mejora; la rúbrica no premia B sobre A | Descartado |
| (Integración PolyBoard / ingeniería inversa) | Automatizar o extraer reglas de PolyBoard | Formato binario cerrado, licencia comercial, frágil | Descartado |

Justificación para el README: *"el razonamiento está en la conversación; el cálculo, en tools deterministas."*

## 5. Flujo principal

![Flujo: del hueco a la planilla de corte, con aprobación humana](../../arquitectura/flujo.svg)

1. El usuario indica tipo de mueble y **medidas del hueco** (ancho × alto × profundidad) y el ambiente.
2. El agente carga la **skill** del tipo de mueble y pregunta, una cosa por vez y en lenguaje llano, las opciones que faltan (ver 6.3). Si una opción técnica importa (p. ej., tipo de corredera), la explica brevemente y propone un valor por defecto.
3. El agente valida factibilidad (tool `validar_diseno`): medidas mínimas, largo de corredera disponible para la profundidad, etc. Si hay error, lo explica y pide corrección.
4. Sugiere combinación de colores (skill de colores + catálogo) y el usuario elige placa(s).
5. Calcula despiece (`calcular_despiece`) y herrajes (`listar_herrajes`).
6. **HITL:** muestra resumen (piezas, cantos, herrajes, placas elegidas). El usuario **aprueba, modifica o rechaza**. Modificar vuelve al paso 2/4 con el estado conservado.
7. Tras aprobar: optimiza corte (`optimizar_corte`) y genera salidas (planilla CSV, plano de corte, lista de herrajes, resumen de materiales).
8. El proyecto queda guardado y puede retomarse en otra sesión.

## 5b. Archivos de referencia (se copian al repo en `data/referencias/` al iniciar)

| Archivo (origen local del usuario) | Uso |
|---|---|
| `C:\Users\ricar\OneDrive\Documents\Sketchup\cocina listado.csv` | Despiece real bajo mesada (oráculo de reglas + casos de evaluación) |
| `C:\Users\ricar\OneDrive\Placares habitaciones consolidado.xlsx` | Despiece real placard (2 placares) |
| `C:\Users\ricar\OneDrive\Documents\Sketchup\cortes vanitory habitacion ppal.xlsx` | Despiece real vanitory |
| `C:\Users\ricar\Downloads\blaetterkatalog.pdf` | Catálogo Häfele (no se versiona: 333 MB; se versionan los datos extraídos con cita de página) |
| `https://grupoeurosa.com/catalogo/Catalogo-2025-Grupo-Euro.pdf` | Catálogo Grupo Euro (opcional, requiere OCR) |
| Páginas de producto `faplaconline.com.ar/home/p/...` | Semilla del catálogo de placas |

Los despieces de referencia actúan como **oráculo** para derivar y verificar reglas; las entradas reconstruidas de cada caso las confirma el usuario durante la construcción (el usuario está disponible).

## 6. Dominio: reglas confirmadas por el usuario

### 6.1 Reglas generales (confirmadas)
- **Descuento por canto:** medida de corte = medida final − **2 mm por cada lado con canto**.
- **Canto sólo en lo que queda a la vista.** Frentes y puertas: 4 lados. Estructura: sólo el/los canto(s) vistos.
- **Fondo de cajón: 5,5 mm** (MDF; el de 3 mm ya no se consigue).
- **Ancho del cajón depende del tipo de corredera** (opción de diseño): cada modelo de corredera define su regla (juego lateral por lado, o fórmula del fabricante). Los despieces reales provistos usan telescópica (≈13 mm por lado).
- Espesor estándar de placa: 18 mm (configurable por producto).
- **Luz de frentes: 2 mm.** Puerta/frente = medida del módulo − 2 mm; 2 mm entre puertas/frentes contiguos. Puertas superpuestas (tapan el canto del lateral).
- **Fondo de cajón ranurado:** ranura de 5 mm de profundidad en laterales/frente/contrafrente del cajón; el fondo penetra **4 mm por lado** (1 mm de juego para que deslice). Fondo = hueco interior + 2×4 mm en ancho y largo.
- **Fondo trasero del mueble:** clavado atrás (no ranurado), 5,5 mm. Faltaba en los despieces de referencia.
- **Bajo mesada y vanitory: zócalo de 100 mm** (estándar).
- **Ancho máximo de módulo de bajo mesada: 900 mm. Luz máxima de estante sin divisor: 900 mm.**

### 6.1b Reglas estructurales derivadas de los despieces (confirmadas)
- **Bajo mesada / vanitory:** laterales a altura total; piso **entre** laterales (módulo 1000 → piso 964); sin techo: travesaños superiores de 80 mm + travesaño frontal de 40 mm.
- **Placard:** la tapa superior apoya **sobre** los laterales (950 = 914 + 36) cuando hay baulera; piso de baulera y estantes **entre** laterales. Es una opción de diseño: sin baulera la regla no aplica. El piso inferior del placard es **opcional** (los de referencia no lo llevan; si el usuario lo pide, se agrega).
- **Placard con puertas corredizas:** las piezas interiores son **80 mm menos profundas** que los laterales (560 → 480), espacio para el kit de corredizas. Con puertas batientes no se reserva ese espacio.
- **Gola:** cada sistema (aluminio J/C, melamina) se modela como dato del catálogo: altura y profundidad del perfil, si requiere cajeado de laterales, reducción del frente, si reemplaza al travesaño frontal. Detalle y fuentes en `docs/investigacion/2026-11-16-estandares-diseno-muebles.md` §5.3.

Base de conocimiento completa (con nivel de confianza por regla: usuario / referencia / fabricante / web / pendiente): `docs/investigacion/2026-11-16-estandares-diseno-muebles.md`.

### 6.1c Modelo de reglas: método y sub-métodos
Cada tipo de mueble tiene un **método de construcción** formado por sub-métodos (casco, cantos, frentes y cajones, herrajes, divisiones, zócalo y gola), guardados como datos en la skill. Una opción del usuario cambia un sub-método y el motor regenera el despiece, sin código nuevo. Concepto tomado de la documentación pública de PolyBoard; ver base de conocimiento §8.

![Una opción de diseño cambia un sub-método](../../arquitectura/metodo.svg)

### 6.2 Fuentes de reglas de herrajes
Datos técnicos públicos de fabricantes; cada regla en el catálogo cita su fuente.
- **Häfele Argentina** — catálogo PDF local (`blaetterkatalog.pdf`, 651 págs., texto extraíble). Sección 8: guías ocultas (8.38), de bolillas/telescópicas (8.43), Matrix Box (8.3–8.31, p. ej. Matrix Box S: ancho cajón = ancho interior − 75 mm; profundidad = largo nominal − 23 mm). Sección 9: puertas corredizas (Slido). Indica artículos en stock en Argentina.
- **Hettich** (vía REHAU en Argentina): guías ocultas con medida de instalación publicada (p. ej. Quadro V6: 10,5 mm con lateral 18 mm).
- **Blum** (distribuidor oficial: Bisagra OH S.A.): fichas técnicas públicas.
- **Grupo Euro** — catálogo PDF 2025 (68 págs., sólo imagen: requiere OCR; opcional, ver 12).
- Bisagras de cazoleta 35 mm: superpuesta / semi-superpuesta / embutida (desde catálogo Häfele).

### 6.3 Opciones por tipo de mueble (contenido de cada skill)
**Bajo mesada (cocina)** — referencia: `cocina listado.csv` (material Faplac *Mont Blanc 072*, canto 2 mm).
- Estructura: laterales, piso, travesaños superiores (80 mm) en lugar de techo, travesaño frontal (40 mm); fondo (sí/no, espesor).
- Base: zócalo o patas regulables; altura.
- Frentes: puertas (cantidad, bisagra), cajones (cantidad, alturas de frente), combinación.
- Corredera: telescópica / oculta (modelo del catálogo).
- Tirador: tirador / perfil **gola** (cambia altura de frentes y travesaños) / push-open.
- División en módulos si el hueco es ancho (ancho máximo por módulo configurable).

**Placard** — referencia: `Placares habitaciones consolidado.xlsx` (Faplac *Ártico 047*, canto 1 mm).
- Laterales a altura total, divisores verticales, baulera superior (tapa/piso), estantes, cajonera interna (cantidad y alturas), barral.
- Puertas: batientes (bisagras) o **corredizas** (sistema del catálogo, p. ej. Häfele Slido; reglas de superposición).

**Vanitory** — referencia: `cortes vanitory habitacion ppal.xlsx` (incluye gola inferior 62 mm).
- Variante de bajo mesada para baño: cajón ancho, estante inferior, divisores, gola. Bacha y mesada fuera de alcance (sólo se descuenta su espacio si corresponde).
- *(Decisión del asistente)* **Usa el mismo generador que bajo mesada** con otros valores por defecto: 2 generadores (bajo mesada, placard), 3 skills. Si falta tiempo, se recorta primero el vanitory.

### 6.4 Colores
Skill de combinaciones: guía de criterios por ambiente y estilo (cuerpo/frentes/gola, contraste, maderas + lisos) mapeada a **productos reales del catálogo** (nombre y código Faplac). Si el uso de RAG aporta (corpus de guías de color), se incorpora; si alcanza con la skill, no (justificar en README).
- *(Decisión del asistente)* Parte determinista: una **tabla de reglas** en la skill (ambiente/estilo → atributos: tono, madera/liso, contraste) que filtra el catálogo. El LLM sólo elige y explica entre los candidatos filtrados. Evaluación: toda sugerencia debe ser un código existente del catálogo y cumplir la regla de su ambiente.

## 7. Arquitectura (agente único)

![Arquitectura del agente de despiece](../../arquitectura/arquitectura.svg)

Nodos del grafo LangGraph (`DisenoState`):
- `intake` → `cargar_skill(tipo)`
- `agente`: el LLM decide preguntar / llamar tool / proponer; `ToolRegistry.execute(tool, args validados con Pydantic)`
- `revision_hitl`: `interrupt()` / `Command(resume=aprobar|modificar|rechazar)`
- `finalizar`: `optimizar_corte` + generar salidas

Endpoints FastAPI: `POST /api/chat`, `GET /api/proyectos/{id}`, `POST /api/proyectos/{id}/aprobacion`. Trazas JSONL por paso (latencia, tokens, costo, errores).

### 7.1 Tools (contratos Pydantic, validación de entrada/salida, errores tipados)
| Tool | Qué hace | Determinista |
|---|---|---|
| `buscar_catalogo` (vía MCP) | Placas, cantos y herrajes por filtros (tipo, color, espesor, marca, stock AR) | sí |
| `validar_diseno` | Chequea factibilidad (mínimos, correderas disponibles, profundidad) | sí |
| `calcular_despiece` | Spec del mueble → lista de piezas (medida final, medida de corte, cantos por lado, material, veta) | sí |
| `listar_herrajes` | Spec → herrajes y cantidades (correderas por largo, bisagras, perfiles gola, tornillería básica opcional) | sí |
| `optimizar_corte` | Piezas + placas → asignación por placa, cantidad de placas, % aprovechamiento, plano | sí |
| `sugerir_colores` | Ambiente/estilo → combinaciones con productos del catálogo | parcialmente (skill + LLM sobre catálogo) |
| `exportar_planilla` | Genera CSV/XLSX con columnas tipo OpenCutList + lista de herrajes | sí |

### 7.2 Skills (`skills/<nombre>/`: `skill.yaml`, `instructions.md`, `examples.json`, `resources/`)
- `bajo-mesada`, `placard`, `vanitory`: opciones, valores por defecto, preguntas en lenguaje llano, reglas de construcción, `allowed_tools`.
- `combinacion-colores`: criterios por ambiente/estilo.
Agregar un tipo de mueble = agregar una carpeta + su generador en el motor de despiece.

### 7.3 Estado y memoria
- Estado de ejecución: `DisenoState` (medidas, opciones elegidas, placas, despiece, decisión HITL) con checkpointer SQLite → se puede pausar en HITL y retomar.
- Persistencia entre sesiones: tabla `proyectos` (id, nombre p. ej. "cocina depto", estado serializado, salidas, fecha).

### 7.4 Integración externa
**Servidor MCP de catálogo** (patrón C13, `mcp` SDK) sobre una base SQLite/JSON con:
- **Placas:** proveedor, código (p. ej. Faplac `233IMPMDP18`), nombre, línea, textura, espesor, **tamaño de placa por producto** (Faplac 1830×2750 mm; fondos/MDF según producto), **tiene_veta**.
- **Cantos:** espesor (0,45 / 1 / 2 mm), ancho, color asociado.
- **Herrajes:** marca, modelo, tipo, largos disponibles, **regla de cálculo** (juego por lado o fórmula), profundidad mínima, fuente (catálogo + página).
Datos semilla: Faplac (páginas de producto públicas), Häfele (catálogo PDF), Hettich/Blum (fichas técnicas). Sin precios.

### 7.5 Optimizador de corte
- Corte guillotina 2D (heurística tipo first-fit decreasing / guillotine bin packing) por material y espesor.
- Respeta veta: piezas con veta no rotan; piezas lisas pueden rotar 90°.
- *(Decisión del asistente)* La veta corre a lo largo del lado largo de la placa (2750). En cada pieza, el "Largo" de la planilla es la dirección de la veta (convención OpenCutList). El optimizador ubica **medidas de corte** (final − cantos) y suma el kerf entre cortes.
- Parámetros configurables: tamaño de placa (del catálogo), espesor de sierra (kerf), refilado de bordes.
- Salida: placas usadas, posición de cada pieza, % de aprovechamiento, plano (SVG/PNG) por placa.

### 7.6 Salidas
- Planilla CSV/XLSX: No., Designación, Cantidad, Largo/Ancho final, Largo/Ancho de corte, Espesor, Material, Canto L1/L2/A1/A2, Veta.
- Lista de herrajes con cantidades y modelo.
- Resumen de materiales: placas por material, metros de canto por tipo.
- Plano de corte por placa.

### 7.7 Modelo LLM
Proveedor configurable vía `.env` (abstracción de proveedor como en el curso). Por defecto **Gemini** (`google-genai`, el usado en el curso); Anthropic como alternativa.

## 8. Evaluación (requisito 8)

- **Tests (pytest):** motor de despiece (reglas de canto, ancho de cajón por tipo de corredera, casos límite), optimizador (sin solapes, dentro de la placa, veta respetada, cantidad ≥ cota por área), contratos de tools, MCP de catálogo, flujo principal con LLM simulado (incl. HITL aprobar/modificar/rechazar).
- **Dataset (~15 casos):** 4–6 reconstruidos de los despieces reales del usuario (entrada = hueco + opciones reconstruidas y confirmadas por el usuario; salida esperada = su despiece ajustado a las reglas confirmadas, p. ej. fondo 5,5 mm, descuento 2 mm) + ~10 casos sintéticos calculados a mano con las reglas validadas.
- **Métricas:** exactitud de piezas (cantidad y medidas ±1 mm), exactitud de cantos, placas usadas vs. cota inferior por área, *task success* del flujo conversacional (llega a despiece aprobado), nº de turnos, latencia, tokens/costo, errores de tools. Resultados en `evals/resultados/`.
- **Trazabilidad:** traza JSONL por ejecución.
- *(Decisión del asistente)* Los tests usan un LLM simulado (sin clave ni costo). El dataset de evaluación del flujo conversacional corre contra el modelo real (Gemini, clave del usuario en `.env`), una pasada por caso; las métricas de despiece y optimización no usan el LLM.

## 9. Cobertura de los 8 requisitos del TFI

| # | Requisito | Cobertura |
|---|---|---|
| 1 | Capacidad agéntica | Decide qué preguntar y qué tool usar; 7 tools validadas; manejo de errores (diseño infactible) |
| 2 | Skill reutilizable | Skills por tipo de mueble + colores |
| 3 | Estado y memoria | Checkpointer SQLite + proyectos guardados entre sesiones |
| 4 | HITL | Aprobación/modificación/rechazo del despiece antes de optimizar y exportar |
| 5 | Integración externa | Servidor MCP de catálogo (placas, cantos, herrajes) |
| 6 | Interfaz | Streamlit + FastAPI |
| 7 | Reproducible | Repo GitHub, README 13 secciones, `.env.example`, Docker, tag `v1.0-tfi` |
| 8 | Calidad | Tests, dataset, métricas, trazas |

## 10. Estructura del repositorio
Según pautas: `src/{agents,tools,skills,memory}`, `mcp_catalogo/`, `tests/`, `evals/{dataset,resultados}`, `docs/arquitectura/`, `README.md`, `.env.example`, `requirements.txt`, `docker-compose.yml`.

## 11. Decisiones

**Del usuario:** agente único (A); bajo mesada + placard/vanitory; optimización real (B) con veta; sin precios, sólo cantidades; catálogo Faplac (+ otros proveedores a futuro); herrajes de Häfele / Grupo Euro (+ Hettich, Blum); descuento 2 mm por lado con canto; canto sólo en lo visible; fondo de cajón 5,5 mm; ancho de cajón según corredera; estado/memoria e integración MCP como se propuso; sugerencia de colores por ambiente (foto a futuro); entrega en GitHub `tigrecapaz-prog`, sin video.

**Del asistente (corregibles):** formato de salida tipo OpenCutList; Streamlit + FastAPI; SQLite para checkpointer, proyectos y catálogo; Gemini por defecto con proveedor configurable; HITL antes de optimizar/exportar; ~15 casos de evaluación; despiece y optimización 100% deterministas.

## 12. Queda para quien construya
- Heurística concreta del optimizador y valores por defecto de kerf/refilado.
- Esquema exacto de tablas y del contrato MCP.
- Diseño de la UI de Streamlit (chat + panel).
- Extracción de datos de catálogos (Häfele por texto; Grupo Euro requiere OCR — opcional, sólo si se necesitan sus modelos).
- Lista concreta de modelos de herrajes a cargar (priorizar stock en Argentina).

## 13. Cronograma propuesto

Orden: primero lo que no depende del LLM (catálogo, reglas, motor de despiece, optimizador), después el agente y la interfaz, al final evaluación y entrega. El plan de implementación detallará cada etapa.

![Cronograma hasta la entrega del 14/12](../../arquitectura/cronograma.svg)

Fuentes editables de los diagramas: `docs/arquitectura/*.html` (generados con la skill diagram-design; validados con sus chequeos de geometría y accesibilidad).

## 14. Riesgos
- Reconstruir entradas de los despieces reales puede introducir errores → confirmar con el usuario.
- Reglas de herrajes heterogéneas entre marcas → modelar la regla como dato (fórmula parametrizada) desde el inicio.
- Alcance: 3 variantes de mueble + optimizador + MCP en 4 semanas → priorizar bajo mesada end-to-end primero.
