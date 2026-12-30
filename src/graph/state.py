from typing import Any, Literal, TypedDict


class SentinelState(TypedDict, total=False):
    question: str
    route: Literal["direct", "incident"]
    db_snapshot: dict[str, Any]
    docs: list[dict[str, Any]]
    relevant_docs: list[dict[str, Any]]
    used_web: bool
    answer: str
    is_supported: bool
    support_reason: str
    retries: int
    sources: list[str]
    trace: list[str]