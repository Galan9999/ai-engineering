import time
from collections.abc import Iterator
from contextlib import contextmanager

import streamlit as st
from anthropic import Anthropic
from openai import OpenAI

from app.config import get_settings
from app.context.examples import format_examples_for_prompt, select_examples
from app.services.llm_service import DEFAULT_MAX_TOKENS, build_system_prompt

try:
    from agent_tracker.client import Tracker
except ImportError:
    Tracker = None

NUM_EXAMPLES = 3

settings = get_settings()
system_prompt = build_system_prompt(num_examples=NUM_EXAMPLES)
cag_context = format_examples_for_prompt(select_examples(NUM_EXAMPLES))


@st.cache_resource
def get_tracker():
    return Tracker(system="estimator-streamlit") if Tracker else None


@contextmanager
def traced_call(prompt: str, metrics: dict) -> Iterator[dict]:
    result: dict = {}
    tracker = get_tracker()
    if tracker is None:
        yield result
        return
    with (
        tracker.run("estimate", input=prompt) as run,
        tracker.span(
            "llm call",
            kind="llm",
            provider=settings.LLM_PROVIDER,
            model=settings.LLM_MODEL,
            input=prompt,
        ) as call,
    ):
        yield result
        call.model = metrics.get("model", settings.LLM_MODEL)
        call.usage(tokens_in=metrics.get("tokens_in"), tokens_out=metrics.get("tokens_out"))
        call.set(first_token_s=metrics.get("first_token_s"), latency_s=metrics.get("latency_s"))
        call.output = run.output = result.get("reply")


def stream_anthropic(messages: list[dict], metrics: dict) -> Iterator[str]:
    client = Anthropic(api_key=settings.ANTHROPIC_API_KEY)
    with client.messages.stream(
        model=settings.LLM_MODEL,
        max_tokens=DEFAULT_MAX_TOKENS,
        system=system_prompt,
        messages=messages,
    ) as stream:
        yield from stream.text_stream
        final = stream.get_final_message()
    metrics["model"] = final.model
    metrics["tokens_in"] = final.usage.input_tokens
    metrics["tokens_out"] = final.usage.output_tokens


def stream_openai(messages: list[dict], metrics: dict) -> Iterator[str]:
    client = OpenAI(api_key=settings.OPENAI_API_KEY)
    response = client.chat.completions.create(
        model=settings.LLM_MODEL,
        max_tokens=DEFAULT_MAX_TOKENS,
        messages=[{"role": "system", "content": system_prompt}, *messages],
        stream=True,
        stream_options={"include_usage": True},
    )
    for chunk in response:
        if chunk.usage:
            metrics["model"] = chunk.model
            metrics["tokens_in"] = chunk.usage.prompt_tokens
            metrics["tokens_out"] = chunk.usage.completion_tokens
        if chunk.choices and (text := chunk.choices[0].delta.content):
            yield text


def stream_llm(messages: list[dict], metrics: dict) -> Iterator[str]:
    provider_stream = stream_anthropic if settings.LLM_PROVIDER == "anthropic" else stream_openai
    metrics["provider"] = settings.LLM_PROVIDER
    start = time.perf_counter()
    for i, text in enumerate(provider_stream(messages, metrics)):
        if i == 0:
            metrics["first_token_s"] = round(time.perf_counter() - start, 2)
        yield text
    metrics["latency_s"] = round(time.perf_counter() - start, 2)


st.title("Estimator")

if "messages" not in st.session_state:
    st.session_state.messages = []

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

if prompt := st.chat_input("Pega una transcripción"):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    metrics: dict = {}
    with st.chat_message("assistant"), traced_call(prompt, metrics) as trace:
        reply = st.write_stream(stream_llm(st.session_state.messages, metrics))
        trace["reply"] = reply
    st.session_state.messages.append({"role": "assistant", "content": reply})
    st.session_state.last_metrics = metrics

with st.sidebar:
    st.header("Última llamada")
    if last := st.session_state.get("last_metrics"):
        st.caption(f"{last['provider']} · {last['model']}")
        col_in, col_out = st.columns(2)
        col_in.metric("Tokens in", last["tokens_in"])
        col_out.metric("Tokens out", last["tokens_out"])
        col_first, col_total = st.columns(2)
        col_first.metric("Primer token", f"{last['first_token_s']} s")
        col_total.metric("Latencia", f"{last['latency_s']} s")
    else:
        st.caption("Todavía no hay llamadas.")

    with st.expander("System prompt"):
        st.code(system_prompt, language=None, wrap_lines=True)
    with st.expander(f"Contexto CAG ({NUM_EXAMPLES} ejemplos)"):
        st.markdown(cag_context)
