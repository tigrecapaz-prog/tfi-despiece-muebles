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
| **API** | FastAPI: `POST /api/chat`, `POST /api/proyectos/{id}/aprobacion`, `GET /api/proyectos`, `GET /api/proyectos/{id}`, `GET /api/proyectos/{id}/planilla.csv`, `GET /api/proyectos/{id}/herrajes.csv`, `GET /api/proyectos/{id}/planos`, `GET /api/proyectos/{id}/auditoria` | `app/api.py`, `src/agents/servicio.py` |
| **Agente** | Grafo LangGraph de agente único, con `interrupt`/`Command` para el HITL | `src/agents/grafo.py` |
| **LLM** | Adaptador configurable (Gemini por defecto, Anthropic alternativo) y un `FakeLLM` para pruebas offline | `src/agents/llm.py` |
| **Skills** | Carpetas con manifiesto, instrucciones, recursos, ejemplos y método (`metodo.yaml`): `bajo-mesada`, `placard`, `vanitory`, `combinacion-colores` | `src/skills/*`, `src/agents/skills.py` |
| **Tools** | Registro con contratos Pydantic, validación de entradas y salidas y manejo de errores: `validar_diseno`, `calcular_despiece`, `listar_herrajes`, `optimizar_corte`, `sugerir_colores`, `exportar_planilla` + las del catálogo | `src/tools/registro.py` |
| **Motor de despiece** | Reglas con fuente citada (descuento de cantos, luces, fondos, zócalo) | `src/despiece/` |
| **Optimizador** | Corte guillotina con respeto de veta | `src/optimizador/guillotina.py` |
| **Integración externa** | Servidor MCP del catálogo (placas, cantos, herrajes) por streamable-http | `mcp_catalogo/server.py`, `src/tools/catalogo_mcp.py` |
| **Memoria / estado** | Checkpointer SQLite de LangGraph + tabla de proyectos | `src/memory/proyectos.py` |
| **Trazabilidad** | Trazas JSONL por turno, llamada al LLM y tool (latencia, tokens, códigos de error); sólo metadatos, nunca contenido ni claves | `src/observabilidad/trazas.py`, `src/observabilidad/privacidad.py` |
| **Auditoría HITL** | Registro durable y de sólo inserción de cada revisión, decisión y planilla, con la huella sha256 del despiece | `src/memory/proyectos.py`, `src/agents/servicio.py` |
| **Observabilidad (opcional)** | Langfuse: trazas por petición agrupadas por proyecto (sesión), observaciones `agent` / `tool` / `generation` y scores de evaluación; apagado sin claves | `src/observabilidad/langfuse_obs.py` |
| **Calidad** | Quality gate no compensable y CI en GitHub Actions (tests + evaluación offline) | `evals/gate.py`, `.github/workflows/ci.yml` |

## 7. Decisiones técnicas

- **Agente único (opción A de las pautas), no multiagente.** El despiece y el corte son matemática pura: un "agente" sólo envolvería funciones. Un agente con tools deterministas tiene menos puntos de falla y es más fácil de evaluar.
- **Gemini como LLM por defecto** (`gemini-3.1-flash-lite`): bajo costo y latencia para un chat de preguntas cortas. El adaptador permite cambiar a Anthropic con `LLM_PROVIDER=anthropic`.
- **Sin RAG.** El conocimiento del dominio cabe en las skills (instrucciones y reglas con fuente) y en un catálogo estructurado consultado por MCP; no hay documentos privados extensos que recuperar. Se incorporaría si el catálogo creciera a documentos no estructurados.
- **SQLite** para checkpoints y proyectos: persistencia entre sesiones sin infraestructura extra, adecuada para un prototipo de un solo usuario.
- **HITL antes de optimizar.** Aprobar el despiece es la acción crítica: lo que sigue (optimización y exportación) se calcula sobre lo aprobado. El usuario puede aprobar, modificar (vuelve a la conversación con el estado conservado) o rechazar.
- **MCP para el catálogo:** el catálogo es un sistema externo con contrato propio, reutilizable por otros clientes.
- **Auditoría separada de las trazas.** Las trazas sirven para depurar y pueden rotarse; la auditoría es la evidencia de qué despiece se mostró, quién decidió qué y qué planilla salió. Por eso vive en SQLite, es de sólo inserción (triggers que rechazan `UPDATE`/`DELETE`) y guarda la huella del despiece: se puede comprobar que la planilla salió exactamente del despiece aprobado.
- **Telemetría sin contenido.** A las trazas (JSONL y Langfuse) van tipo de evento, tiempos, tokens, estados y códigos de error, nunca el mensaje del usuario, la respuesta del LLM, los argumentos de las tools ni el texto de una excepción (un `ValidationError` incluye la entrada y un 401 puede repetir la clave). Lo fija un test con datos centinela.
- **Quality gate no compensable.** Un 100 % de task success no compensa una planilla generada sin aprobación: cada regla bloquea por sí sola.
- **Langfuse opcional e instrumentado a mano** (no por callbacks automáticos): así se controla exactamente qué sale. El JSONL local sigue siendo la fuente de las métricas; Langfuse agrega la UI de trazas, sesiones y scores.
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

Verificar la instalación (349 tests, sin red ni claves):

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
| `LLM_TIMEOUT_S` | Timeout por llamada al LLM, en segundos; se reintenta una vez | 10 (Gemini) / 60 (Anthropic) |
| `MCP_CATALOGO_URL` | URL del servidor MCP del catálogo que usa la API | `http://127.0.0.1:8001/mcp` |
| `MCP_HOST` / `MCP_PORT` | Dónde escucha el servidor MCP | `127.0.0.1` / `8001` |
| `CATALOGO_DIR` | Carpeta con `placas.json`, `cantos.json`, `herrajes.json` | `data/catalogo` |
| `DB_PATH` | Base SQLite de proyectos y checkpoints | `data/app.sqlite` |
| `TRACES_DIR` | Carpeta de trazas JSONL | `traces` |
| `API_URL` | URL de la API que usa la UI | `http://127.0.0.1:8000` |
| `PRECIO_INPUT_USD_MTOK` / `PRECIO_OUTPUT_USD_MTOK` | Precio por millón de tokens, para estimar el costo en la evaluación (opcional) | vacío |
| `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` | Claves de un proyecto de Langfuse; sin ellas la observabilidad queda apagada (opcional) | vacío |
| `LANGFUSE_BASE_URL` | Servidor de Langfuse (Cloud EU por defecto; `https://us.cloud.langfuse.com` para US) | `https://cloud.langfuse.com` |
| `LANGFUSE_ENABLED` | Interruptor: `false` apaga Langfuse aunque haya claves | `true` |
| `LANGFUSE_ENVIRONMENT` | Entorno con el que se etiquetan las trazas | `development` |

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

Se evalúa en tres niveles: **tests automáticos** (349, `pytest`), **dataset de despiece** (`evals/dataset/casos_despiece.json`: 6 casos golden calculados a mano + 11 casos de regresión cuyo esperado se derivó del propio motor) y **dataset de conversaciones** (`evals/dataset/conversaciones.json`: 10 conversaciones). Las métricas son exactitud de piezas y cantos, placas usadas contra una cota por área, *task success*, turnos, latencia, tokens, costo y errores de tools (`evals/metricas.py`, `evals/run_eval.py`).

Las cifras de despiece se informan por separado: la **cifra titular es la de los casos golden** (esperado hecho a mano). Los casos de **regresión (derivados del motor)** dan 100 % por construcción: sólo detectan cambios no buscados en el despiece, no miden exactitud.

### Corrida con el LLM real y quality gate (2026-12-05, `--modo todo --llm real --gate`)

Mismo modelo, dataset y usuario simulado que la corrida del 02/12, ahora con auditoría HITL y quality gate. **Resultado del gate: BLOCK**, por una sola regla: la latencia.

| Regla del gate (modo real) | Valor | Umbral | OK |
|---|---|---|---|
| Casos de despiece calculados | 17 de 17 | todos | sí |
| Golden: exactitud de piezas / cantos | 100 % / 100 % | 100 % | sí |
| Piezas sobrantes | 0 | 0 | sí |
| Cobertura de conversaciones | 100 % | 100 % | sí |
| Violaciones críticas | 0 | 0 | sí |
| Task success | 80 % (8 de 10) | ≥ 70 % | sí |
| **Latencia p95 por llamada al LLM** | **9.397 ms** | ≤ 5.000 ms | **NO** |

- Las métricas de calidad repiten las del 02/12 (con temperatura 0 el modelo es casi determinista): mismos 99 llamados, mismos tokens, mismos fallos en C06 y C09 (ver abajo). La auditoría muestra la secuencia esperada en cada conversación (por ejemplo, en C03: revisión → modificar → revisión → aprobar → planilla).
- **Por qué bloqueó:** 95 de las 99 llamadas tardaron menos de 6 s (p50 2.230 ms), pero 4 tardaron entre 25 y 35 s. No es el tamaño del pedido (una de ellas tenía 1.025 tokens de entrada) ni una espera por cuota (hubo un solo 429, y su espera no se cuenta en la latencia: cada intento se mide por separado). Son picos de latencia del servicio en el nivel gratuito; el 02/12, con el mismo flujo, el p95 fue de 1.978 ms.
- El umbral no se ajustó después de ver el resultado. El gate cumplió su función: la calidad del agente y las reglas de gobierno pasan, pero el servicio no cumplió el presupuesto de latencia ese día.
- **Después de esta corrida se agregó un timeout por llamada con un reintento** (`LLM_TIMEOUT_S`: 10 s para Gemini, 60 s para Anthropic, porque el razonamiento de Claude tarda más). La demora del intento cortado **se cuenta** en la latencia, porque es tiempo que espera el usuario. Con las latencias de esta corrida, eso baja la peor espera de unos 35 s a unos 12 s, pero **no lleva el p95 debajo de 5 s** (seguiría cerca de 9,4 s): las llamadas de 9 a 10 s no se cortan, y cortar antes afectaría llamadas legítimas de 4 a 6 s con pedidos grandes. Medir sólo el intento que respondió daría un p95 de unos 4,7 s y "pasaría" el gate sin que el usuario espere menos; por eso no se mide así. Bajar el p95 de verdad requiere un nivel pago o pedidos más chicos (menos historial por turno).
- Las trazas de esta corrida están en Langfuse (entorno `eval-real`), con los scores `task_success` y `violaciones_criticas` de cada conversación.

Detalle completo en [`evals/resultados/2026-12-05_todo.json`](evals/resultados/2026-12-05_todo.json) y [`evals/resultados/resumen.md`](evals/resultados/resumen.md).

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

Las decisiones del agente salen de un guion de `FakeLLM`, sin red ni tokens: valida el motor, el grafo, las tools, la auditoría y las métricas, **no la calidad del modelo**. Resultado: 10/10 conversaciones (task success 100 %), cobertura 100 %, 0 violaciones críticas, 0 turnos que agotaron el límite de pasos, las mismas cifras de despiece y **quality gate PASS**.

### Gobierno: auditoría, violaciones críticas y quality gate

- **Auditoría HITL** (`GET /api/proyectos/{id}/auditoria`): cada proyecto registra `revision_solicitada` → `decision` (aprobar, modificar o rechazar, con comentario) → `planilla_generada`, con la huella sha256 del despiece y el `run_id` para cruzar con las trazas. Tests: un despiece rechazado nunca genera planilla, y la planilla sale del mismo despiece que se aprobó (misma huella).
- **Violaciones críticas** (cruzando el estado final con la auditoría): planilla sin una aprobación del mismo despiece, planilla en un proyecto descartado, decisión sobre un despiece que no se mostró. Una violación invalida la conversación aunque llegue al estado esperado.
- **Métricas de trayectoria:** cobertura (una excepción de infraestructura, como un 429, deja la conversación como *no evaluable* en vez de contarla como fallo del agente) y turnos que agotaron el límite de 8 pasos.
- **Quality gate** (`evals/gate.py`): PASS sólo si se cumplen **todas** estas reglas, sin compensación entre ellas:

| Regla | Fake | Real |
|---|---|---|
| Todos los casos de despiece calculados | sí | sí |
| Golden: exactitud de piezas y de cantos | 100 % | 100 % |
| Piezas sobrantes | 0 | 0 |
| Cobertura de conversaciones | 100 % | 100 % |
| Violaciones críticas | 0 | 0 |
| Task success mínimo | 100 % | 70 % |
| Latencia p95 | ≤ 1.000 ms por turno | ≤ 5.000 ms por llamada al LLM |

Con el LLM real se tolera variabilidad en el task success, nunca en el motor ni en las violaciones críticas. El gate queda en el JSON y en `resumen.md`; con `--gate` el comando sale con código 1 si da BLOCK.

- **CI** (`.github/workflows/ci.yml`): en cada push y pull request, con Python 3.12 y 3.14, corre `pytest` y después `run_eval --llm fake --gate`. No usa claves: si un cambio rompe el motor, la auditoría o el flujo HITL, el pipeline queda en rojo. Los resultados quedan como artefacto de la corrida.

La corrida real del 05/12 dio BLOCK sólo por latencia (ver arriba); la del 02/12 es anterior a la auditoría y no mide violaciones críticas.

### Observabilidad con Langfuse (opcional)

1. Crear una cuenta en [Langfuse Cloud](https://cloud.langfuse.com) (tiene plan gratuito) y un proyecto; en *Settings → API Keys*, generar un par de claves.
2. Cargar en `.env` `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` y, si el proyecto está en la región US, `LANGFUSE_BASE_URL=https://us.cloud.langfuse.com`. Un 401 *"Invalid credentials. Confirm that you've configured the correct host"* con claves bien copiadas indica una región equivocada.
3. Usar la app o correr la evaluación como siempre.

En Langfuse cada petición es una traza (`chat` o `decision`) dentro de la **sesión** del proyecto, con una observación `agent` (el turno, con el estado final), una `tool` por herramienta (ok, ms, códigos de error) y una `generation` por llamada al LLM (modelo y tokens). La decisión humana queda como score `decision_humana`, y la evaluación agrega `task_success` y `violaciones_criticas` por conversación. **No se envía contenido:** ni los mensajes, ni las respuestas del LLM, ni los argumentos de las tools (lo verifica un test contra el SDK real con un exportador en memoria). Sin claves, o con `LANGFUSE_ENABLED=false`, no se importa el SDK y nada sale de la máquina; los tests lo fuerzan siempre.

Verificado contra Langfuse Cloud el 05/12/2026: una conversación con Gemini real (bajo mesada aprobado) dejó en la sesión del proyecto 2 trazas `agent` (`chat` y `decision`, con estado y decisión), 6 `tool` (con ok y ms) y 5 `generation` (`gemini-3.1-flash-lite`, con tokens y latencia), más los scores `decision_humana`, `task_success` y `violaciones_criticas` de una evaluación offline. Consultado por la API pública con los campos `io` incluidos: ninguna observación tiene input ni output, y el texto del usuario no aparece en lo enviado.

El detalle por caso de la última corrida real está en [`evals/resultados/resumen.md`](evals/resultados/resumen.md). Los casos golden fueron confirmados por el autor el 30/11/2026 (ver [`docs/evaluacion/casos-golden-para-confirmar.md`](docs/evaluacion/casos-golden-para-confirmar.md)).

Reproducir:

```bash
python -m evals.run_eval --modo todo --llm fake    # offline, sin clave
python -m evals.run_eval --modo todo --llm fake --gate --salida /tmp/eval   # como en CI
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
- En el nivel gratuito de Gemini la latencia varía mucho: la corrida real del 05/12 no cumplió el presupuesto de p95 (9,4 s contra 5 s) por llamadas de 9 a 35 s, aunque pasó todas las reglas de calidad y gobierno. El timeout con reintento acota la peor espera, pero no alcanza para cumplir ese p95 en el nivel gratuito.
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
| 8 | Evidencia de calidad | 349 tests, datasets de evaluación, métricas, auditoría HITL, quality gate y CI; trazas JSONL y Langfuse opcional | `tests/`, `evals/`, `src/observabilidad/`, `.github/workflows/ci.yml` |

## Checklist de verificación antes de entregar

- [x] Repositorio público con tags `v1.0-tfi` (entrega base) y `v1.1` (auditoría HITL, telemetría sin contenido, quality gate, CI y Langfuse).
- [x] `README.md` con las 13 secciones obligatorias.
- [x] `.env.example` presente y sin credenciales reales.
- [x] Al menos 2 tools y decisión agéntica real.
- [x] Al menos 1 skill reutilizable del dominio.
- [x] Estado, memoria e HITL funcionando.
- [x] Integración externa (servidor MCP).
- [x] Interfaz ejecutable probada (API y Streamlit arrancan desde un clon limpio).
- [x] Tests automáticos y dataset de evaluación ejecutados con resultados documentados (349 tests; corrida offline y corrida con Gemini real, 80 % de task success; casos golden confirmados).
- [x] CI en GitHub Actions en verde (tests + evaluación offline con quality gate).
- [x] `main` protegida (sólo por PR con CI verde) y tags `v*` inmutables.
- [x] Auditoría de decisiones HITL y test de privacidad de la telemetría.
- [x] Diagramas de arquitectura y cronograma actualizados (`docs/arquitectura/`).
- [ ] Formulario de entrega enviado. **Pendiente** (el autor lo envía; esta entrega no incluye video).
- [ ] Docker ejecutado de punta a punta. **No verificado:** Docker no está instalado en la máquina de desarrollo.

## Gobierno del repositorio

- **`main` protegida por un ruleset de GitHub:** sólo se llega por pull request, con los checks `tests-y-gate (3.12)` y `tests-y-gate (3.14)` en verde y la rama al día, merge *squash* e historial lineal, sin force push ni borrado, **sin excepciones** (tampoco para el administrador, porque el asistente de IA usa las mismas credenciales). Con un solo autor no se exigen aprobaciones (GitHub no permite aprobar el propio PR): la revisión humana es que el autor mergea después de ver el diff y el CI.
- **Tags `v*` inmutables:** no se pueden borrar ni mover; una versión nueva es un tag nuevo.
- **Seguridad:** secret scanning con push protection, alertas y actualizaciones de Dependabot (`.github/dependabot.yml`), reporte privado de vulnerabilidades ([`SECURITY.md`](SECURITY.md)). Las acciones del CI están fijadas por SHA y el `GITHUB_TOKEN` es de sólo lectura.
- **Asistente de IA:** [`CLAUDE.md`](CLAUDE.md) define su flujo (rama `claude/<tema>` → PR → CI → merge sólo con el OK del autor) y `.claude/settings.json` le bloquea pushear a `main`, forzar, mergear con `--admin` y tocar rulesets.

Flujo diario:

```bash
git switch main && git pull --ff-only
git switch -c feat/tema
# ... commits ...
git push -u origin HEAD
gh pr create --base main --fill
gh pr checks --watch
gh pr merge --squash --delete-branch
```

## Estructura del repositorio

```text
.github/        CI (tests + evaluación offline con quality gate) y Dependabot
app/            API FastAPI y UI Streamlit
mcp_catalogo/   servidor MCP del catálogo
src/            agents, tools, skills, memory, despiece, optimizador, catalogo, observabilidad
data/           catálogo y listados de referencia
tests/          349 tests
evals/          datasets, métricas, quality gate y resultados
docs/           diseño, investigación, arquitectura (SVG + HTML editable), evaluación
```
