import uuid
import requests
import streamlit as st

API_URL = "http://localhost:8000"

st.set_page_config(
    page_title="PG-Sentinel | DBOps Copilot",
    page_icon="🛡️",
    layout="wide",
)

if "thread_id" not in st.session_state:
    st.session_state.thread_id = f"inc-{uuid.uuid4().hex[:8]}"
if "messages" not in st.session_state:
    st.session_state.messages = []
if "last_trace" not in st.session_state:
    st.session_state.last_trace = []
if "last_sources" not in st.session_state:
    st.session_state.last_sources = []

# --- Sidebar ---
with st.sidebar:
    st.title("🛡️ PG-Sentinel")
    st.caption("Self-RAG PostgreSQL DBOps Agent")

    st.text_input("Incident Thread ID", value=st.session_state.thread_id, disabled=True)
    if st.button("New Incident Session", use_container_width=True):
        st.session_state.thread_id = f"inc-{uuid.uuid4().hex[:8]}"
        st.session_state.messages = []
        st.session_state.last_trace = []
        st.session_state.last_sources = []
        st.rerun()

    st.divider()
    st.subheader("Quick Demo Prompts")
    quick_prompts = [
        "Queries are hanging on orders table, what should I check first?",
        "FATAL: sorry, too many clients already",
        "High CPU due to slow queries on orders",
        "What is the latest Postgres 17 autovacuum tuning advice?",
    ]
    for q in quick_prompts:
        if st.button(q, use_container_width=True):
            st.session_state["pending_prompt"] = q

    st.divider()
    with st.expander("Last Agent Trace", expanded=True):
        if st.session_state.last_trace:
            for step in st.session_state.last_trace:
                st.code(step, language="text")
            if st.session_state.last_sources:
                st.markdown(f"**Sources:** {', '.join(st.session_state.last_sources)}")
        else:
            st.info("Send a message to inspect the Self-RAG trace.")

    st.divider()
    if st.button("Re-ingest Runbooks", use_container_width=True):
        with st.spinner("Ingesting runbooks into Qdrant..."):
            try:
                r = requests.post(f"{API_URL}/ingest", timeout=60)
                r.raise_for_status()
                st.success(f"Ingested {r.json()['chunks_ingested']} chunks.")
            except Exception as exc:
                st.error(f"Ingest failed: {exc}")

# --- Main Chat ---
st.header("PostgreSQL Incident Copilot")

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

prompt = st.chat_input("Describe the Postgres issue or ask a question...")
if "pending_prompt" in st.session_state:
    prompt = st.session_state.pop("pending_prompt")

if prompt:
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Inspecting live DB & verifying runbooks..."):
            try:
                resp = requests.post(
                    f"{API_URL}/chat",
                    json={"question": prompt, "thread_id": st.session_state.thread_id},
                    timeout=120,
                )
                resp.raise_for_status()
                data = resp.json()
                answer = data["answer"]
                st.session_state.last_trace = data.get("trace", [])
                st.session_state.last_sources = data.get("sources", [])
                st.markdown(answer)
                st.session_state.messages.append({"role": "assistant", "content": answer})
                st.rerun()
            except Exception as exc:
                st.error(f"API Error: {exc}")