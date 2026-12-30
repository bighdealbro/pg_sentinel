from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from src.config import get_settings
from src.connectors.postgres import PostgresConnector
from src.graph.workflow import run_sentinel
from src.ingest import ingest_runbooks

app = FastAPI(title="PG-Sentinel API", version="1.0.0")


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=2000)
    thread_id: str = Field(default="incident-1", min_length=1, max_length=100)


class ChatResponse(BaseModel):
    answer: str
    route: str
    used_web: bool
    is_supported: bool
    sources: list[str]
    trace: list[str]


@app.get("/health")
def health():
    settings = get_settings()
    try:
        db_info = PostgresConnector().test_connection()
        db_status = "connected"
    except Exception as exc:
        db_info = {"error": str(exc)}
        db_status = "unreachable"
    return {
        "status": "ok",
        "db_status": db_status,
        "db_info": db_info,
        "llm_model": settings.llm_model,
        "qdrant_collection": settings.qdrant_collection,
    }


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    try:
        return run_sentinel(question=req.question, thread_id=req.thread_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/ingest")
def reingest():
    try:
        chunks = ingest_runbooks()
        return {"status": "ok", "chunks_ingested": chunks}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))