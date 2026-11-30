import streamlit as st

from anthropic import Anthropic
from openai import OpenAI

from app.config import get_settings
from app.services.llm_service import DEFAULT_MAX_TOKENS, build_system_prompt

settings = get_settings()
system_prompt = build_system_prompt()


def ask_llm(messages: list[dict]) -> str:
    if settings.LLM_PROVIDER == "anthropic":
        client = Anthropic(api_key=settings.ANTHROPIC_API_KEY)
        response = client.messages.create(
            model=settings.LLM_MODEL,
            max_tokens=DEFAULT_MAX_TOKENS,
            system=system_prompt,
            messages=messages,
        )
        return response.content[0].text
    client = OpenAI(api_key=settings.OPENAI_API_KEY)
    response = client.chat.completions.create(
        model=settings.LLM_MODEL,
        max_tokens=DEFAULT_MAX_TOKENS,
        messages=[{"role": "system", "content": system_prompt}, *messages],
    )
    return response.choices[0].message.content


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

    with st.spinner("Estimando…"):
        reply = ask_llm(st.session_state.messages)
    st.session_state.messages.append({"role": "assistant", "content": reply})
    with st.chat_message("assistant"):
        st.markdown(reply)
