from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_qdrant import QdrantVectorStore
from qdrant_client import QdrantClient
from qdrant_client.http.models import Distance, VectorParams
from src.config import get_settings


def get_embeddings() -> GoogleGenerativeAIEmbeddings:
    settings = get_settings()
    return GoogleGenerativeAIEmbeddings(
        model=settings.embedding_model,
        google_api_key=settings.gemini_api_key.get_secret_value(),
        output_dimensionality=settings.embedding_dimensions,
    )


def get_qdrant_client() -> QdrantClient:
    settings = get_settings()
    api_key = settings.qdrant_api_key.get_secret_value() or None
    return QdrantClient(
        url=settings.qdrant_url,
        api_key=api_key,
        prefer_grpc=False,
    )


def ensure_collection(client: QdrantClient) -> None:
    settings = get_settings()
    if not client.collection_exists(settings.qdrant_collection):
        client.create_collection(
            collection_name=settings.qdrant_collection,
            vectors_config=VectorParams(
                size=settings.embedding_dimensions,
                distance=Distance.COSINE,
            ),
        )


def get_vector_store() -> QdrantVectorStore:
    settings = get_settings()
    client = get_qdrant_client()
    ensure_collection(client)
    return QdrantVectorStore(
        client=client,
        collection_name=settings.qdrant_collection,
        embedding=get_embeddings(),
    )


def get_retriever(k: int | None = None):
    settings = get_settings()
    return get_vector_store().as_retriever(
        search_kwargs={"k": k or settings.top_k}
    )