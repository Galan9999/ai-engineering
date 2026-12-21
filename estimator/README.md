# Estimator — Servicio IA de estimación de software

Servicio IA en FastAPI que estima proyectos de software a partir de un formulario tipado. Es la pieza Python del programa **Master en AI Engineering**: un endpoint pensado para ser consumido por un backend de negocio (Rails, Streamlit u otro), no por un usuario final.

A partir de la **Sesión 04** el contrato es deliberadamente estrecho:
- entrada tipada (`description` + tres enums),
- salida en texto libre,
- prompt fuera del código en templates Jinja2 versionados (`app/prompts/<use_case>/<version>/`).

La inteligencia adicional (output estructurado, guardrails, cache semántico) se construye encima de esta base en directo.

## Sesión 05: memoria conversacional y adjuntos (rama `pre-session-05`)

La rama parte de `session_4_live` (el final de la Sesión 04) y convierte el estimator en una conversación
iterativa sobre un mismo proyecto.

### Endpoints nuevos

| Método | Ruta | Qué hace |
|---|---|---|
| `POST` | `/sessions` | Crea una sesión vacía y devuelve `{"session_id": "<uuid4>"}` |
| `GET` | `/sessions/{session_id}` | Devuelve el `project_metadata`, los turnos en la ventana y `max_turns` |
| `POST` | `/sessions/{session_id}/estimate` | `multipart/form-data`: `transcript` (obligatorio), `attachments` (0..n PDF/Word) y, opcionales, `project_type`, `detail_level`, `output_format` |

```bash
SID=$(curl -s -X POST localhost:8000/sessions | jq -r .session_id)
curl -s -X POST localhost:8000/sessions/$SID/estimate \
  -F 'transcript=We are scoping Rutas, an internal tool to plan delivery routes. FastAPI + PostgreSQL, three people.' \
  -F 'attachments=@spec.pdf'
```

Los parámetros tipados de la Sesión 04 viajan como campos `Form` con valores por defecto (`web_saas`, `medium`,
`phases_table`), para que la llamada mínima sean los dos campos del enunciado. Errores: 404 si la sesión no
existe, 415 si un adjunto no es PDF/Word o no tiene texto, 400 si salta un guardrail de entrada, 502 si el LLM
falla.

### Historial frente a memoria

- **Historial** (`ConversationHistory`): los pares user+assistant que viajan en el array `messages`. Es una
  ventana deslizante con `deque(maxlen=MAX_TURNS)` (`SESSION_MAX_TURNS`, 6 por defecto): al entrar el turno 7,
  el 1 sale solo. El system prompt **no** se guarda en el historial: `to_messages_list(system_prompt)` lo pone
  delante en cada llamada, regenerado con el metadata del momento, así que es invariante.
- **Memoria** (`ProjectMetadata`): los hechos del proyecto (`project_name`, `assumed_team_size`,
  `mentioned_technologies`, `agreed_scope`, `constraints`, `rejected_options`). Vive aparte del historial y se
  inyecta en el bloque `<project_metadata>` de `estimation/v2/system.j2`, vacío en el primer turno. Sobrevive
  cuando la ventana descarta los turnos donde se dijo.
- En el historial, el turno del usuario se guarda como transcripción más la **lista de nombres** de adjuntos, no
  su texto completo: el contenido del documento llega al LLM en su turno y al extractor de metadata, y lo que
  importa de él queda en la memoria. Así un PDF grande no se reenvía en los 6 turnos siguientes.
- **Volatilidad aceptada:** las sesiones viven en un `dict` del proceso (`SessionStore`). Un reinicio o un
  segundo worker las pierde. Para esta fase basta: el objetivo es separar historial y memoria, no persistirlos.
  El siguiente paso sería Redis o PostgreSQL detrás de la misma interfaz `create`/`get`.

### Adjuntos: camino B, extracción local

`app/attachments/extractor.py` extrae el texto con `pypdf` (PDF) y `python-docx` (Word, párrafos y tablas), y
`render_attachments` lo concatena con el separador `--- attachment: nombre.pdf ---` dentro de un bloque
`<attachments>` del user prompt. Por qué B y no la Files API:

- Funciona igual con OpenAI y Anthropic, que es justo lo que abstrae el wrapper con fallback de la Sesión 03.
  Con la Files API, el fallback se rompe si el fichero se subió a otro proveedor.
- Se testea sin red y sin mocks del proveedor.
- El texto pasa por los guardrails de entrada (un PDF también puede traer prompt injection) y el system prompt
  avisa de que el contenido de `<attachments>` son datos, no instrucciones.
- Prepara el chunking del módulo de RAG.

Límites: 10 MB por fichero y 30.000 caracteres de texto (se marca `[truncated]`). Un PDF escaneado sin capa de
texto se rechaza con 415: para eso haría falta OCR o el camino A.

### Cómo se extrae el `project_metadata`: extractor LLM

Tras cada respuesta, `MetadataExtractor` hace una segunda llamada estructurada (Instructor con
`response_model=ProjectMetadata`, prompt `metadata_extraction/v1`) con los hechos ya conocidos, el turno del
usuario (con adjuntos) y la estimación. Lo extraído se **fusiona** con lo anterior (`ProjectMetadata.merge`):
los campos escalares nuevos sustituyen a los viejos y las listas se unen sin duplicados.

Por qué extractor y no heurística: los hechos llegan en lenguaje natural («descartamos la app móvil», «salimos
en marzo») y en documentos, y una regex no los pilla sin un vocabulario cerrado. Cuesta una llamada más por
turno (se puede apuntar a un modelo barato con `METADATA_EXTRACTION_MODEL`) y es **fail-open**: si la
extracción falla, se conserva el metadata anterior y la estimación se devuelve igual.

### Totales calculados en código

En la ruta de sesiones el LLM devuelve un `EstimationDraft` (summary, confidence y fases) y el servicio calcula
`total_cost_eur` y `total_duration_weeks` sumando las fases antes de construir el `EstimationResult` de
siempre. Con historial, `gpt-4o-mini` agotaba los 7 intentos de Instructor sin cuadrar la suma: lo que el código
puede calcular no se le pide al modelo. Los validadores del `EstimationResult` siguen ahí como red de seguridad.

### Caché

La ruta de sesiones no usa la caché exacta ni la semántica de la Sesión 04: la respuesta depende del historial
y del metadata, no solo de la transcripción, y una clave que no los incluya serviría estimaciones de otro
proyecto.

### Cliente Streamlit

`streamlit_app.py` crea una sesión al cargar (el `session_id` va en `st.session_state`), muestra la
conversación, acepta varios adjuntos y enseña en la barra lateral el `project_metadata` y los turnos en la
ventana. El botón **New conversation** pide una sesión nueva y resetea el estado.

### Tests de la sesión

```bash
cd estimator
uv run pytest tests/test_sessions_models.py tests/test_sessions_metadata.py \
  tests/test_sessions_attachments.py tests/test_sessions_window.py tests/test_attachments_extractor.py
```

Integración con `httpx.AsyncClient` sobre la app real, con un LLM falso inyectado vía `dependency_overrides`
que guarda cada array `messages` recibido:

- `test_sessions_metadata.py`: dos turnos encadenados; el metadata se acumula (nombre, tecnologías, equipo) y
  el system prompt del segundo turno ya lleva `Project name: Rutas`.
- `test_sessions_attachments.py`: la misma transcripción con y sin un PDF generado en el test; el texto del
  PDF llega al LLM con su separador y la estimación con el PDF sale más cara. Un `.txt` devuelve 415.
- `test_sessions_window.py`: 8 turnos en la misma sesión; ningún array enviado supera `1 + 2·6 + 1` mensajes,
  el turno 0 ya no está en la última llamada y `history_turns` se queda en 6.

## Cómo levantar

### Con Docker (recomendado)

```bash
cd estimator
cp .env.example .env  # añade al menos OPENAI_API_KEY o ANTHROPIC_API_KEY
docker compose up --build
```

El servicio queda en `http://localhost:8000` (Swagger en `/docs`, health en `/health`). Redis arranca como servicio vecino para el cache exact-match del wrapper.

### Sin Docker

```bash
cd estimator
uv sync
uv run uvicorn app.main:app --reload
```

### Probar el endpoint

```bash
curl -X POST http://localhost:8000/api/v1/estimate \
  -H "Content-Type: application/json" \
  -d '{
    "description": "A small B2B SaaS to manage employee equipment loans across teams. Role-based access, audit trail, weekly digest.",
    "project_type": "web_saas",
    "detail_level": "medium",
    "output_format": "phases_table"
  }'
```

Respuesta:

```json
{
  "text": "| phase | duration_weeks | cost_eur | confidence_pct | …",
  "prompt_version": "v1"
}
```

### Cliente Streamlit

El cliente Streamlit es un formulario que construye el JSON y muestra el `text` recibido. Corre fuera de Docker y consume la API por HTTP:

```bash
cd estimator
uv run streamlit run streamlit_app.py
# Abrir http://localhost:8501
```

La URL del servicio se lee de `ESTIMATOR_API_BASE_URL` (default `http://localhost:8000`).

## Cómo testar

```bash
cd estimator
uv run pytest
```

La batería corre en milisegundos sin tocar APIs externas. Cubre cuatro categorías:

- `tests/test_schemas.py` — validaciones del `EstimationRequest` (longitudes, enums, campos obligatorios).
- `tests/test_prompts.py` — render del template `v1`: `description` aparece dentro de `<project_description>`, los bloques condicionales por `output_format` y `detail_level` solo se incluyen cuando aplica, y `StrictUndefined` falla early ante variables faltantes.
- `tests/test_estimate_endpoint.py` — endpoint con el wrapper LLM mockeado vía `app.dependency_overrides`: comprueba el contrato 200/422, que `system_prompt` y `user_message` viajan separados, y que la respuesta lleva `prompt_version="v1"`.
- `tests/test_llm_wrapper.py` y `tests/test_cache.py` — wrapper y cache de la Sesión 03, intactos.

## Estructura del proyecto

```
estimator/
├── app/
│   ├── main.py                        # FastAPI app, CORS, lifespan, /health
│   ├── config.py                      # Settings (Pydantic Settings, .env)
│   ├── dependencies.py                # Singletons cacheados: cache + LLMWrapper
│   ├── routers/
│   │   └── estimations.py             # POST /api/v1/estimate
│   ├── schemas/
│   │   └── estimation.py              # EstimationRequest, EstimationResponse, enums
│   ├── prompts/
│   │   ├── loader.py                  # Environment Jinja2 + render_estimation_prompt
│   │   └── estimation/
│   │       └── v1/
│   │           ├── system.j2          # rol + reglas + bloques condicionales + include
│   │           ├── user.j2            # bloque <project_description>
│   │           └── examples.j2        # few-shot examples
│   └── services/
│       ├── llm_wrapper.py             # LiteLLM Router con fallback y cost tracking
│       └── cache.py                   # Redis exact-match cache
├── tests/
│   ├── test_schemas.py
│   ├── test_prompts.py
│   ├── test_estimate_endpoint.py
│   ├── test_llm_wrapper.py
│   └── test_cache.py
├── streamlit_app.py                   # Formulario que consume /api/v1/estimate
├── Dockerfile                         # Multi-stage con uv
├── docker-compose.yml                 # Servicio IA + Redis
└── pyproject.toml
```

### Versionado de prompts

La estructura `app/prompts/<use_case>/<version>/` no es opcional: `v1/` ya existe desde el primer día porque versionar un prompt es la forma más barata de habilitar A/B testing y rollback en producción. Cuando una iteración del prompt se cocina, se crea `v2/` al lado y `render_estimation_prompt(request, version="v2")` lo recoge sin tocar router ni schemas.

Lo que vive **fuera** del template (en código): el contrato (`EstimationRequest`), el switch de versión y el wrapper. Todo lo demás (rol del modelo, reglas, ejemplos, formatos de salida, niveles de detalle) vive dentro del `.j2`. Si para cambiar el comportamiento del modelo hay que tocar Python, la separación está rota.

## Variables de entorno

| Variable | Default | Notas |
|---|---|---|
| `OPENAI_API_KEY` | — | Requerido al menos uno de los dos |
| `ANTHROPIC_API_KEY` | — | Requerido al menos uno de los dos |
| `PRIMARY_MODEL` | `gpt-4o-mini` | Modelo principal del Router |
| `FALLBACK_MODEL` | `claude-haiku-4-5-20251001` | Se usa si el primario falla |
| `REDIS_URL` | `redis://localhost:6379` | Cache exact-match |
| `CACHE_TTL` | `86400` | Segundos |
| `APP_ENV` | `development` | Controla el renderer de structlog |
| `SESSION_MAX_TURNS` | `6` | Turnos user+assistant en la ventana deslizante |
| `METADATA_EXTRACTION_MODEL` | — | Modelo del extractor de metadata; si falta, el primario |
| `ESTIMATOR_API_BASE_URL` | `http://localhost:8000` | Lo lee el cliente Streamlit |

`get_settings()` es un singleton cacheado con `lru_cache`: cualquier cambio en `.env` requiere reiniciar uvicorn (no basta con `--reload`).

---

> Este proyecto forma parte del **Master en AI Engineering** y es la base sobre la que se construye en directo el resto de la Sesión 04 (output estructurado, guardrails, cache semántico).
