import json
from typing import Literal
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel, Field
from tavily import TavilyClient
from src.config import get_settings
from src.connectors.postgres import PostgresConnector
from src.connectors.vector_store import get_retriever


# --- Structured Output Schemas ---
class RouteDecision(BaseModel):
    route: Literal["direct", "incident"] = Field(
        description=(
            "'direct' for general PostgreSQL definitions/syntax questions. "
            "'incident' for troubleshooting, performance, locks, connections, "
            "errors, or questions about the live database."
        )
    )


class RelevanceGrade(BaseModel):
    is_relevant: bool = Field(
        description="True if this document contains actionable guidance for the user's question."
    )


class SupportGrade(BaseModel):
    is_supported: bool = Field(
        description=(
            "True if the answer's SQL commands and claims are strictly grounded in "
            "the provided evidence and do not suggest destructive actions like DROP/TRUNCATE."
        )
    )
    reason: str = Field(description="Brief explanation of the grounding verdict.")


# --- Helpers ---
def _get_llm() -> ChatGoogleGenerativeAI:
    settings = get_settings()
    return ChatGoogleGenerativeAI(
        model=settings.llm_model,
        google_api_key=settings.gemini_api_key.get_secret_value(),
    )
def _extract_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            block.get("text", "") if isinstance(block, dict) else str(block)
            for block in content
        )
    return str(content)


def _format_evidence(state: dict) -> str:
    parts = []
    if state.get("db_snapshot"):
        parts.append(
            f"### Live Database Snapshot (read-only)\n"
            f"```json\n{json.dumps(state['db_snapshot'], indent=2, default=str)}\n```"
        )
    for i, doc in enumerate(state.get("relevant_docs", []), 1):
        parts.append(f"### Source {i}: {doc['source']}\n{doc['content']}")
    return "\n\n".join(parts) if parts else "No evidence retrieved."


# --- Graph Nodes ---
def route_question(state: dict) -> dict:
    question = state["question"]
    llm = _get_llm().with_structured_output(RouteDecision)
    result = llm.invoke(
        f"Classify this PostgreSQL DBOps question:\n\n{question}"
    )
    trace = list(state.get("trace", []))
    trace.append(f"[Route] Classified as '{result.route}'")
    return {
        "route": result.route,
        "retries": 0,
        "used_web": False,
        "trace": trace,
    }


def answer_direct(state: dict) -> dict:
    llm = _get_llm()
    resp = llm.invoke(
        f"You are PG-Sentinel, a concise PostgreSQL DBOps assistant. "
        f"Answer this general question clearly and safely (never suggest DROP/TRUNCATE "
        f"for troubleshooting):\n\n{state['question']}"
    )
    trace = list(state.get("trace", []))
    trace.append("[Direct] Answered using LLM knowledge (no retrieval needed)")
    return {
        "answer": _extract_text(resp.content),
        "is_supported": True,
        "sources": ["LLM general knowledge"],
        "trace": trace,
    }


def inspect_and_retrieve(state: dict) -> dict:
    trace = list(state.get("trace", []))

    # 1. Pull live read-only Postgres metrics
    try:
        db_snapshot = PostgresConnector().get_health_snapshot()
        conns = db_snapshot.get("connections", {})
        locks = len(db_snapshot.get("blocked_locks", []))
        trace.append(
            f"[DB Tool] Live snapshot fetched "
            f"(connections: {conns.get('used_connections')}/{conns.get('max_connections')}, "
            f"blocked locks: {locks})"
        )
    except Exception as exc:
        db_snapshot = {"error": str(exc)}
        trace.append(f"[DB Tool] Unavailable ({exc})")

    # 2. Retrieve runbook chunks from Qdrant
    retrieved = get_retriever().invoke(state["question"])
    docs = [
        {"source": d.metadata.get("source", "unknown"), "content": d.page_content}
        for d in retrieved
    ]
    trace.append(f"[Retrieve] Pulled {len(docs)} chunk(s) from Qdrant")

    return {"db_snapshot": db_snapshot, "docs": docs, "trace": trace}


def grade_documents(state: dict) -> dict:
    question = state["question"]
    llm = _get_llm().with_structured_output(RelevanceGrade)
    relevant = []
    for doc in state.get("docs", []):
        verdict = llm.invoke(
            f"Question: {question}\n\n"
            f"Document ({doc['source']}):\n{doc['content']}\n\n"
            f"Is this document relevant to solving the question?"
        )
        if verdict.is_relevant:
            relevant.append(doc)

    trace = list(state.get("trace", []))
    trace.append(
        f"[Grade] {len(relevant)}/{len(state.get('docs', []))} chunk(s) marked relevant"
    )
    return {"relevant_docs": relevant, "trace": trace}


def web_search_fallback(state: dict) -> dict:
    settings = get_settings()
    trace = list(state.get("trace", []))
    api_key = settings.tavily_api_key.get_secret_value().strip()

    if not api_key:
        trace.append("[Web Fallback] Skipped (TAVILY_API_KEY not set)")
        return {"relevant_docs": [], "used_web": False, "trace": trace}

    try:
        client = TavilyClient(api_key=api_key)
        res = client.search(
            query=f"PostgreSQL {state['question']}",
            max_results=3,
        )
        web_docs = [
            {
                "source": r.get("url", "web"),
                "content": r.get("content", ""),
            }
            for r in res.get("results", [])
        ]
        trace.append(f"[Web Fallback] Fetched {len(web_docs)} result(s) via Tavily")
        return {"relevant_docs": web_docs, "used_web": True, "trace": trace}
    except Exception as exc:
        trace.append(f"[Web Fallback] Failed ({exc})")
        return {"relevant_docs": [], "used_web": False, "trace": trace}
def generate_answer(state: dict) -> dict:
    evidence = _format_evidence(state)
    llm = _get_llm()
    feedback = ""
    if state.get("retries", 0) > 0 and state.get("support_reason"):
        feedback = (
            f"\nPrevious draft failed grounding check: {state['support_reason']}\n"
            f"Revise strictly using the evidence below.\n"
        )

    prompt = (
        "You are PG-Sentinel, a cautious PostgreSQL DBOps incident copilot.\n"
        "Use ONLY the provided evidence (live DB snapshot + runbooks/web results) "
        "to propose safe, step-by-step diagnostic and mitigation advice.\n"
        "Safety rules: Never recommend DROP TABLE, TRUNCATE, or killing active writes "
        "as a first step. Always prefer pg_cancel_backend before pg_terminate_backend.\n"
        f"{feedback}\n"
        f"## Evidence\n{evidence}\n\n"
        f"## User Question\n{state['question']}"
    )
    resp = llm.invoke(prompt)
    sources = sorted({d["source"] for d in state.get("relevant_docs", [])})
    if state.get("db_snapshot") and "error" not in state["db_snapshot"]:
        sources.insert(0, "live_pg_stat_activity")

    trace = list(state.get("trace", []))
    trace.append(f"[Generate] Drafted answer (attempt {state.get('retries', 0) + 1})")
    return {"answer": _extract_text(resp.content), "sources": sources, "trace": trace}


def verify_grounding(state: dict) -> dict:
    evidence = _format_evidence(state)
    llm = _get_llm().with_structured_output(SupportGrade)
    verdict = llm.invoke(
        f"## Evidence\n{evidence}\n\n"
        f"## Draft Answer\n{state['answer']}\n\n"
        f"Verify whether the draft answer is strictly supported by the evidence "
        f"and free of unsafe destructive SQL."
    )
    retries = state.get("retries", 0)
    trace = list(state.get("trace", []))
    status = "Supported" if verdict.is_supported else "Not supported"
    trace.append(f"[Verify] {status} — {verdict.reason}")

    return {
        "is_supported": verdict.is_supported,
        "support_reason": verdict.reason,
        "retries": retries if verdict.is_supported else retries + 1,
        "trace": trace,
    }