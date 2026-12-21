from __future__ import annotations

import os

import httpx
import streamlit as st
from dotenv import load_dotenv

from app.schemas.estimation import DetailLevel, OutputFormat, ProjectType

load_dotenv()

API_BASE_URL = os.getenv("ESTIMATOR_API_BASE_URL", "http://localhost:8000").rstrip("/")
SESSIONS_ENDPOINT = f"{API_BASE_URL}/sessions"
TIMEOUT = httpx.Timeout(180.0, connect=10.0)


def create_session() -> None:
    response = httpx.post(SESSIONS_ENDPOINT, timeout=TIMEOUT)
    response.raise_for_status()
    st.session_state.session_id = response.json()["session_id"]
    st.session_state.turns = []
    st.session_state.metadata = {}
    st.session_state.history_turns = 0


def render_result(result: dict) -> None:
    st.markdown(result["summary"])
    cols = st.columns(3)
    cols[0].metric("Total", f"{result['total_cost_eur']:,} €")
    cols[1].metric("Weeks", result["total_duration_weeks"])
    cols[2].metric("Confidence", f"{result['confidence_pct']} %")
    st.table(
        [
            {
                "Phase": p["name"],
                "Weeks": p["duration_weeks"],
                "Cost (€)": p["cost_eur"],
                "Summary": p["summary"],
            }
            for p in result["phases"]
        ]
    )


st.set_page_config(page_title="Software Estimator", page_icon="📊", layout="wide")

if "session_id" not in st.session_state:
    try:
        create_session()
    except httpx.HTTPError as exc:
        st.error(f"Could not create a session at `{SESSIONS_ENDPOINT}`: {exc}")
        st.stop()

st.title("Software Estimator")
st.caption("Refine the estimation turn by turn. The service remembers the project in progress.")

for turn in st.session_state.turns:
    with st.chat_message("user"):
        st.markdown(turn["transcript"])
        if turn["attachments"]:
            st.caption("📎 " + ", ".join(turn["attachments"]))
    with st.chat_message("assistant"):
        render_result(turn["result"])

with st.form("estimation_form", clear_on_submit=True):
    transcript = st.text_area(
        "Transcript",
        height=160,
        placeholder="Paste the meeting transcript or describe what changed since the last turn…",
    )
    files = st.file_uploader(
        "Attachments (PDF or Word)", type=["pdf", "docx"], accept_multiple_files=True
    )
    col1, col2, col3 = st.columns(3)
    project_type = col1.selectbox("Project type", [t.value for t in ProjectType], index=1)
    detail_level = col2.selectbox("Detail level", [d.value for d in DetailLevel], index=1)
    output_format = col3.selectbox("Output format", [f.value for f in OutputFormat], index=0)
    submitted = st.form_submit_button("Send", type="primary")

if submitted:
    if len(transcript.strip()) < 20:
        st.error("The transcript must be at least 20 characters long.")
    else:
        endpoint = f"{SESSIONS_ENDPOINT}/{st.session_state.session_id}/estimate"
        upload = [("attachments", (f.name, f.getvalue(), f.type)) for f in files or []]
        data = {
            "transcript": transcript.strip(),
            "project_type": project_type,
            "detail_level": detail_level,
            "output_format": output_format,
        }
        with st.spinner("Estimating…"):
            try:
                response = httpx.post(endpoint, data=data, files=upload, timeout=TIMEOUT)
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                st.error(f"Service returned {exc.response.status_code}: {exc.response.text}")
            except httpx.HTTPError as exc:
                st.error(f"Could not reach the estimator at `{endpoint}`: {exc}")
            else:
                body = response.json()
                st.session_state.turns.append(
                    {
                        "transcript": transcript.strip(),
                        "attachments": body["attachments"],
                        "result": body["result"],
                    }
                )
                st.session_state.metadata = body["project_metadata"]
                st.session_state.history_turns = body["history_turns"]
                st.rerun()

with st.sidebar:
    st.header("Project memory")
    st.caption("`project_metadata`: facts kept across turns, injected in the system prompt.")
    st.json(st.session_state.metadata or {})
    st.header("History")
    st.caption("Sliding window sent to the LLM on every turn.")
    st.markdown(f"**Turns in window:** {st.session_state.history_turns}")
    st.code(st.session_state.session_id, language="text")
    if st.button("New conversation"):
        create_session()
        st.rerun()
