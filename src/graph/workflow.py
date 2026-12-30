import sqlite3
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from src.config import get_settings
from src.graph.nodes import (
    answer_direct,
    generate_answer,
    grade_documents,
    inspect_and_retrieve,
    route_question,
    verify_grounding,
    web_search_fallback,
)
from src.graph.state import SentinelState


def _decide_after_route(state: SentinelState) -> str:
    return "direct" if state.get("route") == "direct" else "incident"


def _decide_after_grade(state: SentinelState) -> str:
    return "generate" if state.get("relevant_docs") else "web_search"


def _decide_after_verify(state: SentinelState) -> str:
    settings = get_settings()
    if state.get("is_supported"):
        return "end"
    if state.get("retries", 0) <= settings.max_retries:
        return "retry"
    return "end"


def build_graph():
    settings = get_settings()
    builder = StateGraph(SentinelState)

    builder.add_node("route_question", route_question)
    builder.add_node("answer_direct", answer_direct)
    builder.add_node("inspect_and_retrieve", inspect_and_retrieve)
    builder.add_node("grade_documents", grade_documents)
    builder.add_node("web_search_fallback", web_search_fallback)
    builder.add_node("generate_answer", generate_answer)
    builder.add_node("verify_grounding", verify_grounding)

    builder.add_edge(START, "route_question")
    builder.add_conditional_edges(
        "route_question",
        _decide_after_route,
        {"direct": "answer_direct", "incident": "inspect_and_retrieve"},
    )
    builder.add_edge("answer_direct", END)

    builder.add_edge("inspect_and_retrieve", "grade_documents")
    builder.add_conditional_edges(
        "grade_documents",
        _decide_after_grade,
        {"generate": "generate_answer", "web_search": "web_search_fallback"},
    )
    builder.add_edge("web_search_fallback", "generate_answer")
    builder.add_edge("generate_answer", "verify_grounding")
    builder.add_conditional_edges(
        "verify_grounding",
        _decide_after_verify,
        {"retry": "generate_answer", "end": END},
    )

    conn = sqlite3.connect(str(settings.sqlite_db), check_same_thread=False)
    checkpointer = SqliteSaver(conn)
    return builder.compile(checkpointer=checkpointer)


graph = build_graph()

def _extract_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            block.get("text", "") if isinstance(block, dict) else str(block)
            for block in content
        )
    return str(content)


def run_sentinel(question: str, thread_id: str = "default-incident") -> dict:
    config = {"configurable": {"thread_id": thread_id}}
    result = graph.invoke({"question": question, "trace": []}, config=config)
    return {
        "answer": _extract_text(result.get("answer", "")),
        "route": result.get("route", ""),
        "used_web": result.get("used_web", False),
        "is_supported": result.get("is_supported", False),
        "sources": result.get("sources", []),
        "trace": result.get("trace", []),
    }