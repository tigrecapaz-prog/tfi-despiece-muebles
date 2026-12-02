# Agente de despiece de muebles de melamina

Trabajo Final Integrador (TFI) de la *Certificación Profesional en Desarrollador de Agentes de IA* (ITBA Educación Ejecutiva, cohorte 2026). Entrega: 14/12/2026.

## 1. Nombre del proyecto

**Agente de despiece de muebles de melamina** (repositorio `tfi-despiece-muebles`): un agente conversacional que convierte el hueco de un mueble en una planilla de corte, un plan de optimización de placas y una lista de herrajes.

## 2. Integrantes

- Ricardo Diego Año Vera

## 3. Problema

Diseñar un mueble de melamina exige hoy un programa especializado (PolyBoard, SketchUp + OpenCutList) lleno de opciones con nomenclatura técnica que una persona común no entiende. Además el despiece depende de detalles que el usuario desconoce: un cajón con corredera telescópica no tiene el mismo ancho que uno con guía oculta, los cantos sólo van en lo visible y se descuentan del corte, el fondo se clava o se ranura según el caso, etc. Un error de pocos milímetros arruina la compra de placas.

## 4. Usuario / Destinatario

- **Principal:** una persona sin conocimientos de carpintería que quiere un mueble a medida y necesita saber qué materiales pedir y cómo se corta.
- **Secundario:** el propio autor, que conoce el oficio y quiere acelerar sus despieces.

Con la salida del sistema el usuario puede pedir cotización a un proveedor o a un carpintero sin depender de nadie para entender qué necesita.

## 5. Descripción

El usuario describe en lenguaje llano el mueble (tipo, medidas del hueco, ambiente). El agente va preguntando, una cosa por vez, sólo lo que falta y explica cada opción técnica cuando importa. Soporta **bajo mesada de cocina**, **placard** (puertas corredizas o batientes) y **vanitory** (incluye variante con gola).

Flujo principal:

1. El usuario indica tipo de mueble, medidas y ambiente.
2. El agente carga la *skill* del mueble y completa los datos faltantes preguntando en lenguaje simple.
3. Valida factibilidad (`validar_diseno`): medidas mínimas, largo de corredera según la profundidad, etc.
4. Sugiere combinación de colores con placas reales del catálogo.
5. Calcula despiece y herrajes con funciones deterministas (`calcular_despiece`, `listar_herrajes`).
6. **Human-in-the-Loop:** muestra el resumen y el usuario **aprueba, modifica o rechaza**.
7. Tras aprobar, optimiza el corte (`optimizar_corte`) y exporta la planilla CSV, el plano de corte y la lista de herrajes.
8. El proyecto queda guardado en SQLite y puede retomarse en otra sesión (`GET /api/proyectos/{id}` devuelve la conversación y el último resumen).

Principio de diseño: **el razonamiento está en la conversación; el cálculo, en tools deterministas.** El LLM nunca calcula medidas: copia lo que dijo el usuario con su unidad ("1,20 m", "60 cm") y las tools convierten a milímetros, reparten los anchos de los módulos y validan placas, tamaños y medidas mínimas antes de pedir la aprobación.

![Flujo: del hueco a la planilla de corte, con aprobación humana](docs/arquitectura/flujo.svg)

## 6. Arquitectura

![Arquitectura del sistema](docs/arquitectura/arquitectura.svg)

| Componente | Qué es | Dónde |
|---|---|---|
| **UI** | Chat Streamlit, usable sin tocar código | `app/ui.py`, `app/cliente_api.py` |
| **API** | FastAPI: `POST /api/chat`, `POST /api/proyectos/{id}/aprobacion`, `GET /api/proyectos`, `GET /api/proyectos/{id}`, `GET /api/proyectos/{id}/planilla.csv`, `GET /api/proyectos/{id}/herrajes.csv`, `GET /api/proyectos/{id}/planos` | `app/api.py`, `src/agents/servicio.py` |
| **Agente** | Grafo LangGraph de agente único, con `interrupt`/`Command` para el HITL | `src/agents/grafo.py` |
| **LLM** | Adaptador configurable (Gemini por defecto, Anthropic alternativo) y un `FakeLLM` para pruebas offline | `src/agents/llm.py` |
| **Skills** | Carpetas con manifiesto, instrucciones, recursos, ejemplos y método (`metodo.yaml`): `bajo-mesada`, `placard`, `vanitory`, `combinacion-colores` | `src/skills/*`, `src/agents/skills.py` |
| **Tools** | Registro con contratos Pydantic, validación de entradas y salidas y manejo de errores: `validar_diseno`, `calcular_despiece`, `listar_herrajes`, `optimizar_corte`, `sugerir_colores`, `exportar_planilla` + las del catálogo | `src/tools/registro.py` |
| **Motor de despiece** | Reglas con fuente citada (descuento de cantos, luces, fondos, zócalo) | `src/despiece/` |
| **Optimizador** | Corte guillotina con respeto de veta | `src/optimizador/guillotina.py` |
| **Integración externa** | Servidor MCP del catálogo (placas, cantos, herrajes) por streamable-http | `mcp_catalogo/server.py`, `src/tools/catalogo_mcp.py` |
| **Memoria / estado** | Checkpointer SQLite de LangGraph + tabla de proyectos | `src/memory/proyectos.py` |
| **Trazabilidad** | Trazas JSONL por turno, llamada al LLM y tool (latencia, tokens, errores) | `src/observabilidad/trazas.py` |

## 7. Decisiones técnicas

- **Agente único (opción A de las pautas), no multiagente.** El despiece y el corte son matemática pura: un "agente" sólo envolvería funciones. Un agente con tools deterministas tiene menos puntos de falla y es más fácil de evaluar.
- **Gemini como LLM por defecto** (`gemini-3.1-flash-lite`): bajo costo y latencia para un chat de preguntas cortas. El adaptador permite cambiar a Anthropic con `LLM_PROVIDER=anthropic`.
- **Sin RAG.** El conocimiento del dominio cabe en las skills (instrucciones y reglas con fuente) y en un catálogo estructurado consultado por MCP; no hay documentos privados extensos que recuperar. Se incorporaría si el catálogo creciera a documentos no estructurados.
- **SQLite** para checkpoints y proyectos: persistencia entre sesiones sin infraestructura extra, adecuada para un prototipo de un solo usuario.
- **HITL antes de optimizar.** Aprobar el despiece es la acción crítica: lo que sigue (optimización y exportación) se calcula sobre lo aprobado. El usuario puede aprobar, modificar (vuelve a la conversación con el estado conservado) o rechazar.
- **MCP para el catálogo:** el catálogo es un sistema externo con contrato propio, reutilizable por otros clientes.
- **Medidas en milímetros** (`float`), descuento de 2 mm por lado con canto, fondo trasero 5,5 mm, luz de frentes 2 mm, zócalo 100 mm; cada regla cita su fuente (`fuente:` en YAML/JSON). Base de conocimiento en `docs/investigacion/2026-11-16-estandares-diseno-muebles.md`; diseño completo en `docs/superpowers/specs/2026-11-16-agente-despiece-design.md`.

## 8. Instalación

Requisitos: Python 3.12 o superior (se probó en 3.14) y git. Docker es opcional.

PowerShell (Windows):

```powershell
git clone https://github.com/tigrecapaz-prog/tfi-despiece-muebles.git
cd tfi-despiece-muebles
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Bash (Linux / macOS / Git Bash):

```bash
git clone https://github.com/tigrecapaz-prog/tfi-despiece-muebles.git
cd tfi-despiece-muebles
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt   # en Git Bash: .venv/Scripts/python.exe
```

Verificar la instalación (305 tests, sin red ni claves):

```powershell
.venv\Scripts\python.exe -m pytest
```

```bash
.venv/bin/python -m pytest
```

## 9. Configuración

Copiar `.env.example` a `.env` y completar la clave del proveedor elegido. **`.env` está en `.gitignore`; nunca se versiona.**

```powershell
Copy-Item .env.example .env
```

```bash
cp .env.example .env
```

| Variable | Para qué sirve | Valor por defecto |
|---|---|---|
| `LLM_PROVIDER` | Proveedor del LLM: `gemini` o `anthropic` | `gemini` |
| `GEMINI_API_KEY` | Clave de Gemini (obligatoria si `LLM_PROVIDER=gemini`) | vacío |
| `GEMINI_MODEL` | Modelo de Gemini | `gemini-3.1-flash-lite` |
| `ANTHROPIC_API_KEY` | Clave de Anthropic (sólo si `LLM_PROVIDER=anthropic`) | vacío |
| `ANTHROPIC_MODEL` | Modelo de Anthropic | `claude-sonnet-5-5` |
| `MCP_CATALOGO_URL` | URL del servidor MCP del catálogo que usa la API | `http://127.0.0.1:8001/mcp` |
| `MCP_HOST` / `MCP_PORT` | Dónde escucha el servidor MCP | `127.0.0.1` / `8001` |
| `CATALOGO_DIR` | Carpeta con `placas.json`, `cantos.json`, `herrajes.json` | `data/catalogo` |
| `DB_PATH` | Base SQLite de proyectos y checkpoints | `data/app.sqlite` |
| `TRACES_DIR` | Carpeta de trazas JSONL | `traces` |
| `API_URL` | URL de la API que usa la UI | `http://127.0.0.1:8000` |
| `PRECIO_INPUT_USD_MTOK` / `PRECIO_OUTPUT_USD_MTOK` | Precio por millón de tokens, para estimar el costo en la evaluación (opcional) | vacío |

Los tests y la evaluación offline no necesitan ninguna clave.

## 10. Ejecución

### Local (guía verificada)

Se necesitan **tres procesos**, cada uno en su terminal y desde la raíz del repo. Orden: MCP, API, UI.

PowerShell:

```powershell
# Terminal 1: catálogo MCP (puerto 8001)
.venv\Scripts\python.exe -m mcp_catalogo.server
# Terminal 2: API (puerto 8000)
.venv\Scripts\python.exe -m uvicorn app.api:app --port 8000
# Terminal 3: interfaz (puerto 8501)
.venv\Scripts\python.exe -m streamlit run app/ui.py --server.port 8501
```

Bash:

```bash
python -m mcp_catalogo.server                          # terminal 1
python -m uvicorn app.api:app --port 8000              # terminal 2
python -m streamlit run app/ui.py --server.port 8501   # terminal 3
```

(Con el entorno virtual activado, o anteponiendo `.venv/bin/` o `.venv\Scripts\`.) Abrir <http://localhost:8501>.

### Docker

```bash
cp .env.example .env     # completar GEMINI_API_KEY
docker compose up --build
```

Levanta `mcp` (8001), `api` (8000) y `ui` (8501), publicados sólo en `127.0.0.1` (no hay autenticación: no exponerlos a la red). `./data` se monta como volumen para conservar la base SQLite y `./traces` para las trazas. Abrir <http://localhost:8501>.

> **Nota de honestidad:** `Dockerfile` y `docker-compose.yml` están escritos y su YAML se validó, pero **no se ejecutaron** porque Docker no está instalado en la máquina de desarrollo. La vía verificada de punta a punta es la guía local de arriba, probada desde un clon limpio.

## 11. Uso

Recorrido principal (bajo mesada de cocina, el caso base del motor):

1. Abrir <http://localhost:8501> y escribir, por ejemplo: *"Necesito un mueble bajo mesada de cocina de 800 de ancho, 900 de alto y 600 de profundidad, con dos puertas y un estante."*
2. El agente confirma lo que entendió, ofrece valores por defecto para lo que falta (placa, bisagras, zócalo) y explica las opciones técnicas en lenguaje llano.
3. Opcionalmente pide sugerencias de color ("es una cocina chica y luminosa") y elegís una placa del catálogo.
4. El agente calcula el despiece y muestra un **resumen para revisar**: piezas, cantos, herrajes y placas elegidas.
5. Elegís **Aprobar**, **Modificar** (por ejemplo, "que sean tres estantes") o **Rechazar**.
6. Al aprobar, el sistema optimiza el corte y ofrece para descargar la planilla de corte y la lista de herrajes (CSV), y los planos de corte de cada placa.
7. El proyecto queda guardado. En la barra lateral, **Mis proyectos** lista los proyectos guardados: elegís uno y **Abrir proyecto** recupera la conversación, el estado y el último despiece; si estaba esperando aprobación vuelven a aparecer los botones, y si estaba finalizado, la planilla y los planos. **Nuevo proyecto** empieza otro.

También se puede usar la API directamente (documentación interactiva en <http://localhost:8000/docs>).

## 12. Evaluación

Se evalúa en tres niveles: **tests automáticos** (305, `pytest`), **dataset de despiece** (`evals/dataset/casos_despiece.json`: 6 casos golden calculados a mano + 11 casos de regresión cuyo esperado se derivó del propio motor) y **dataset de conversaciones** (`evals/dataset/conversaciones.json`: 10 conversaciones). Las métricas son exactitud de piezas y cantos, placas usadas contra una cota por área, *task success*, turnos, latencia, tokens, costo y errores de tools (`evals/metricas.py`, `evals/run_eval.py`).

Las cifras de despiece se informan por separado: la **cifra titular es la de los casos golden** (esperado hecho a mano). Los casos de **regresión (derivados del motor)** dan 100 % por construcción: sólo detectan cambios no buscados en el despiece, no miden exactitud.

### Corrida con el LLM real (2026-12-02, `--modo todo --llm real`, Gemini `gemini-3.1-flash-lite`, nivel gratuito)

En las conversaciones, un **usuario simulado** (el mismo modelo, con otras instrucciones) contesta las preguntas del agente a partir de lo que pidió el usuario del caso; las decisiones de la revisión (aprobar, modificar, rechazar) salen del guion. Sus tokens no se cuentan como costo del agente.

| Métrica | Resultado |
|---|---|
| Casos de despiece | 17 (17 calculados sin error) |
| **Golden (6 casos, confirmados por el autor): exactitud de piezas / cantos** | **100,0 % / 100,0 %** |
| Golden: placas usadas vs. cota por área | 15 vs. 14 (exceso 1, razón 1,07) |
| Regresión, derivados del motor (11 casos): piezas / cantos | 100,0 % / 100,0 % (por construcción) |
| Regresión: placas usadas vs. cota por área | 28 vs. 26 (exceso 2, razón 1,08) |
| Errores de tools (despiece) | 0 de 34 |
| Conversaciones | 10 |
| **Task success** | **80,0 %** (8 de 10) |
| Turnos promedio | 6,30 |
| Latencia p50 / p95 por llamada al LLM | 1.399 ms / 1.978 ms (n=99) |
| Tokens del agente | 1.013.835 entrada / 10.315 salida en 99 llamadas |
| Errores del LLM | 0 |
| Errores de tools (conversaciones) | 3 de 54 llamadas (5,6 %) |
| Costo estimado | USD 0 en el nivel gratuito de Gemini (con precios pagos: definir `PRECIO_*_USD_MTOK`) |

Fallos y lo que mostraron (detalle y transcripciones en [`evals/resultados/2026-12-02_todo.json`](evals/resultados/2026-12-02_todo.json)):

- **Primera corrida (8/10):** C07 falló porque "57 de fondo" llegó como 57 mm, y C08 porque el agente propuso alturas de cajón calculadas por él. Se corrigió con la validación `medida_sospechosa` y con `n_cajones` (la tool reparte el alto). En la segunda corrida, C07 y C08 pasan.
- **Segunda corrida (8/10, la de la tabla):** en C06 (placard de 1,20 m con un solo cuerpo) y C09 (un solo módulo de 100 cm) **el agente hizo cumplir bien reglas confirmadas** (luz máxima de estante y ancho máximo de módulo de 900 mm), explicó el problema y propuso dividir. El usuario simulado insistió en mantener el diseño hasta agotar los turnos. Es una limitación del simulador (su regla de "no cambiar lo pedido" no distingue medidas totales de estructura interna), no del agente.
- Durante las pruebas con el modelo real se corrigieron además: argumentos de tools como texto JSON (Gemini aplanaba los objetos anidados), esquema completo de la espec en la descripción de las tools, tope de tokens de salida y reintentos ante 429/503.

### Corrida offline con LLM simulado (`--llm fake`)

Las decisiones del agente salen de un guion de `FakeLLM`, sin red ni tokens: valida el motor, el grafo, las tools y las métricas, **no la calidad del modelo**. Resultado: 10/10 conversaciones (task success 100 %) y las mismas cifras de despiece.

El detalle por caso está en [`evals/resultados/resumen.md`](evals/resultados/resumen.md). Los casos golden fueron confirmados por el autor el 30/11/2026 (ver [`docs/evaluacion/casos-golden-para-confirmar.md`](docs/evaluacion/casos-golden-para-confirmar.md)).

Reproducir:

```bash
python -m evals.run_eval --modo todo --llm fake    # offline, sin clave
python -m evals.run_eval --modo todo --llm real    # requiere GEMINI_API_KEY en .env
```

## 13. Limitaciones

No-objetivos del diseño (trabajo futuro):

- **Sin precios ni cotización:** sólo cantidades de materiales.
- Sin conexión con proveedores ni carpinteros por zona.
- No sugiere colores a partir de una foto del ambiente.
- Sólo bajo mesada, placard y vanitory; alacena, cajonera suelta y otros muebles serían nuevas skills.
- Sin integración ni automatización de PolyBoard/SketchUp.
- Bacha y mesada del vanitory fuera de alcance.

Limitaciones conocidas:

- La evaluación con LLM real se hizo con un modelo chico en el nivel gratuito (15 pedidos por minuto, 500 por día) y con un usuario simulado: el 80 % de task success es una medición sobre 10 conversaciones, no una garantía. El simulador a veces insiste contra reglas de construcción válidas (casos C06 y C09).
- Los casos golden aún no fueron confirmados por el autor.
- Prototipo de un solo usuario (SQLite); sin autenticación.
- El catálogo es una selección acotada de placas, cantos y herrajes.
- El agente depende de la disponibilidad de la API del LLM; el motor y los tests funcionan sin ella.
- Docker no se probó en la máquina de desarrollo.

---

## Cumplimiento de requisitos del TFI

| # | Requisito | Cómo se cumple | Archivos |
|---|---|---|---|
| 1 | Capacidad agéntica (≥ 2 tools, validación, errores) | Agente LangGraph que decide qué tool usar; 6 tools propias + catálogo MCP; contratos Pydantic y errores devueltos al modelo | `src/agents/grafo.py`, `src/tools/registro.py`, `src/tools/contratos.py` |
| 2 | Skill reutilizable | 4 skills con manifiesto, instrucciones, recursos y ejemplos | `src/skills/`, `src/agents/skills.py` |
| 3 | Estado y memoria | Estado del grafo, checkpointer SQLite y tabla de proyectos retomables | `src/agents/estado.py`, `src/memory/proyectos.py` |
| 4 | HITL | `interrupt` antes de optimizar: aprobar, modificar o rechazar | `src/agents/grafo.py`, `app/api.py` |
| 5 | Integración externa | Servidor MCP del catálogo (streamable-http) | `mcp_catalogo/server.py`, `src/tools/catalogo_mcp.py` |
| 6 | Interfaz accesible | Chat Streamlit + API FastAPI | `app/ui.py`, `app/api.py` |
| 7 | Ejecución reproducible | `README.md`, `.env.example`, `requirements.txt`, `Dockerfile`, `docker-compose.yml`, guía local verificada | este archivo, `.env.example`, `Dockerfile`, `docker-compose.yml` |
| 8 | Evidencia de calidad | 305 tests, datasets de evaluación, métricas y trazas | `tests/`, `evals/`, `src/observabilidad/trazas.py` |

## Checklist de verificación antes de entregar

- [x] Repositorio público con tag `v1.0-tfi`.
- [x] `README.md` con las 13 secciones obligatorias.
- [x] `.env.example` presente y sin credenciales reales.
- [x] Al menos 2 tools y decisión agéntica real.
- [x] Al menos 1 skill reutilizable del dominio.
- [x] Estado, memoria e HITL funcionando.
- [x] Integración externa (servidor MCP).
- [x] Interfaz ejecutable probada (API y Streamlit arrancan desde un clon limpio).
- [x] Tests automáticos y dataset de evaluación ejecutados con resultados documentados (305 tests; corrida offline y corrida con Gemini real, 80 % de task success; casos golden confirmados).
- [x] Diagramas de arquitectura y cronograma actualizados (`docs/arquitectura/`).
- [ ] Formulario de entrega enviado. **Pendiente** (el autor lo envía; esta entrega no incluye video).
- [ ] Docker ejecutado de punta a punta. **No verificado:** Docker no está instalado en la máquina de desarrollo.

## Estructura del repositorio

```text
app/            API FastAPI y UI Streamlit
mcp_catalogo/   servidor MCP del catálogo
src/            agents, tools, skills, memory, despiece, optimizador, catalogo, observabilidad
data/           catálogo y listados de referencia
tests/          305 tests
evals/          datasets, métricas y resultados
docs/           diseño, investigación, arquitectura (SVG + HTML editable), evaluación
```
