# Sesión 3 · Interfaz de chat con Streamlit para el estimador

## Enunciado

Poner una interfaz de chat delante del estimador de la Sesión 2: el usuario pega la transcripción de una reunión
y recibe la estimación de tareas, horas y coste. La rama sale de `session_2_live` y reutiliza su configuración y su
system prompt. Por niveles: chat básico (nivel 1), respuesta en streaming (nivel 2) y una barra lateral con el system
prompt, el contexto CAG y las métricas de la última llamada (nivel 3, opcional).

## Qué se practica

- El modelo de ejecución de Streamlit: el script entero se vuelve a ejecutar en cada interacción, y
  `st.session_state` es lo único que sobrevive entre ejecuciones.
- `st.chat_message` y `st.chat_input` para montar el chat, con el historial reenviado al modelo en cada turno.
- Streaming con los dos SDK: `client.messages.stream(...).text_stream` en Anthropic y `stream=True` con
  `chunk.choices[0].delta.content` en OpenAI, filtrando los chunks sin contenido.
- Generadores (`yield`, `yield from`) y `st.write_stream`, que pinta los trozos según llegan y devuelve el texto
  completo para guardarlo en el historial.
- Cambiar de proveedor solo con `LLM_PROVIDER` y `LLM_MODEL` en el `.env`.
- Métricas de cada llamada en streaming: tokens con `get_final_message().usage` en Anthropic y con
  `stream_options={"include_usage": True}` en OpenAI (llegan en un último chunk sin `choices`), tiempo hasta el
  primer token y latencia total.
- `st.sidebar` escrita al final del script, para que lea las métricas de la llamada que acaba de terminar.

## Ficheros

- `estimator/pyproject.toml`: añade `streamlit`.
- `estimator/streamlit_app.py`: la app de chat; `stream_llm` llama al proveedor configurado, va devolviendo el
  texto por trozos y rellena las métricas que enseña la barra lateral.

## Extra, fuera del enunciado: trazas en un tracker propio

Además de lo que pide el ejercicio, cada llamada se puede enviar a un tracker de agentes que me estoy construyendo
aparte (runs y spans con tokens, modelo y latencia, en la línea de Langfuse). El import es opcional: sin el paquete
`agent_tracker` instalado, la app funciona igual y no traza nada. Va en un commit aparte para que se pueda revisar
o descartar por separado.

## Cómo ejecutarlo

```bash
cd estimator
uv sync
cp .env.example .env   # y rellena LLM_PROVIDER, LLM_MODEL y la clave del proveedor
uv run streamlit run streamlit_app.py
```

Pega una transcripción en el chat; la estimación aparece en streaming.

## Qué he aprendido

- Un 401 no siempre es una clave caducada: también sale cuando la clave de un proveedor está en la variable del
  otro. Hay que mirar el prefijo (`sk-ant-` frente a `sk-proj-`) y el proveedor que la recibe. Un 401 no se
  reintenta ni se resuelve cambiando de proveedor.
- `get_settings()` está cacheado con `@lru_cache` en un módulo importado: Streamlit vuelve a ejecutar el script, pero
  no los módulos, así que un cambio en el `.env` exige reiniciar el proceso.
- Con streaming, el spinner sobra: el texto que va apareciendo ya indica que el modelo está trabajando.
- El mismo mensaje da estimaciones distintas en cada ejecución, y eso hay que tenerlo en cuenta antes de cachear
  las respuestas.
