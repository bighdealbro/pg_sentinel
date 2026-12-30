from functools import lru_cache
from pathlib import Path
from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


def _quote_dsn_value(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("'", "\\'")
    return f"'{escaped}'"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Target PostgreSQL (strictly read-only user)
    pg_host: str = "localhost"
    pg_port: int = Field(default=5433, ge=1, le=65535)
    pg_db: str = "appdb"
    pg_user: str = "sentinel_ro"
    pg_password: SecretStr = SecretStr("")

    # Gemini LLM & Embeddings (reads GEMINI_API_KEY or GOOGLE_API_KEY)
    gemini_api_key: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    )
    llm_model: str = "gemini-3.6-flash"
    embedding_model: str = "gemini-embedding-2"
    embedding_dimensions: int = Field(default=768, ge=128, le=3072)

    # Web Search Fallback
    tavily_api_key: SecretStr = SecretStr("")

    # Local Storage
    runbooks_dir: Path = BASE_DIR / "runbooks"
    sqlite_db: Path = BASE_DIR / "sentinel_memory.db"

    # Qdrant Vector Store
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: SecretStr = SecretStr("")
    qdrant_collection: str = "pg_sentinel_runbooks"

    # Self-RAG parameters
    top_k: int = Field(default=4, ge=1)
    max_retries: int = Field(default=2, ge=0)

    @property
    def pg_dsn(self) -> str:
        params = {
            "host": self.pg_host,
            "port": str(self.pg_port),
            "dbname": self.pg_db,
            "user": self.pg_user,
            "password": self.pg_password.get_secret_value(),
        }
        return " ".join(f"{k}={_quote_dsn_value(v)}" for k, v in params.items())

    @property
    def runbooks_path(self) -> Path:
        return self.runbooks_dir.resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()