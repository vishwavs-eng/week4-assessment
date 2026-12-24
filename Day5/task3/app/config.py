import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    chroma_path: str = "./data/chroma"
    collection_name: str = "documents"
    embedding_provider: str = "chroma"
    chunk_size: int = 1000
    chunk_overlap: int = 150
    top_k: int = 4
    relevance_threshold: float = 0.8
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = "https://api.openai.com/v1"
    crm_base_url: str = "http://127.0.0.1:8001"
    crm_timeout: float = 5.0
    # Local demo default only; set DATABASE_URL in the environment
    # anywhere outside a local demo. See scripts/check_secrets.py.
    database_url: str = (
        "postgresql+psycopg://assistant_readonly:"
        "assistant_readonly_password@localhost:5432/orders"
    )
    # Explicit browser origins allowed by CORS. Local development only by
    # default; set CORS_ORIGINS to your real frontend origin(s) in
    # production. A wildcard ("*") is rejected on purpose.
    cors_origins: tuple[str, ...] = (
        "http://localhost:8000",
        "http://127.0.0.1:8000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    )

    @classmethod
    def from_env(cls) -> "Settings":
        settings = cls(
            chroma_path=os.getenv("CHROMA_PATH", "./data/chroma"),
            collection_name=os.getenv("CHROMA_COLLECTION", "documents"),
            embedding_provider=os.getenv("EMBEDDING_PROVIDER", "chroma").lower(),
            chunk_size=int(os.getenv("CHUNK_SIZE", "1000")),
            chunk_overlap=int(os.getenv("CHUNK_OVERLAP", "150")),
            top_k=int(os.getenv("TOP_K", "4")),
            relevance_threshold=float(os.getenv("RELEVANCE_THRESHOLD", "0.8")),
            openai_api_key=os.getenv("OPENAI_API_KEY", ""),
            openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            openai_base_url=os.getenv(
                "OPENAI_BASE_URL", "https://api.openai.com/v1"
            ).rstrip("/"),
            crm_base_url=os.getenv(
                "CRM_BASE_URL", "http://127.0.0.1:8001"
            ).rstrip("/"),
            crm_timeout=float(os.getenv("CRM_TIMEOUT", "5")),
            database_url=os.getenv(
                "DATABASE_URL",
                "postgresql+psycopg://assistant_readonly:"
                "assistant_readonly_password@localhost:5432/orders",
            ),
            cors_origins=_parse_cors_origins(os.getenv("CORS_ORIGINS", "")),
        )
        if settings.chunk_size <= 0:
            raise ValueError("CHUNK_SIZE must be greater than 0")
        if not 0 <= settings.chunk_overlap < settings.chunk_size:
            raise ValueError("CHUNK_OVERLAP must be smaller than CHUNK_SIZE")
        if settings.top_k <= 0:
            raise ValueError("TOP_K must be greater than 0")
        return settings


def _parse_cors_origins(raw: str) -> tuple[str, ...]:
    """Parse comma-separated CORS_ORIGINS; fall back to dev defaults."""
    origins = tuple(
        origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()
    )
    if not origins:
        return Settings.cors_origins
    if "*" in origins:
        raise ValueError(
            "CORS_ORIGINS must list explicit origins, not '*'. "
            "Set it to your frontend origin, e.g. https://app.example.com"
        )
    return origins
