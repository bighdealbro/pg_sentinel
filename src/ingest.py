import uuid
from pathlib import Path
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from src.config import get_settings
from src.connectors.vector_store import get_vector_store


def ingest_runbooks(runbooks_dir: Path | None = None) -> int:
    settings = get_settings()
    target_dir = runbooks_dir or settings.runbooks_path

    docs = []
    for file_path in sorted(target_dir.glob("*.md")):
        content = file_path.read_text(encoding="utf-8")
        docs.append(Document(page_content=content, metadata={"source": file_path.name}))

    if not docs:
        print(f"No .md runbooks found in {target_dir}")
        return 0

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=600,
        chunk_overlap=80,
        separators=["\n## ", "\n### ", "\n\n", "\n", " "],
    )
    chunks = splitter.split_documents(docs)

    vector_store = get_vector_store()
    # Deterministic UUIDs so re-running ingest updates instead of duplicating
    ids = [
        str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{c.metadata['source']}-{i}"))
        for i, c in enumerate(chunks)
    ]
    vector_store.add_documents(documents=chunks, ids=ids)

    print(
        f"Ingested {len(chunks)} chunks from {len(docs)} runbooks into "
        f"Qdrant collection '{settings.qdrant_collection}'"
    )
    return len(chunks)


if __name__ == "__main__":
    ingest_runbooks()