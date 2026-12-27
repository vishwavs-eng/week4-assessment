"""Settings loaded from environment variables (and a local .env if present).

The API key is only ever read from the environment / .env file, which is
gitignored. Never hardcode a real key in source code.
"""
import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _load_dotenv() -> None:
    """Tiny .env loader (KEY=VALUE lines); real environment wins."""
    env_file = PROJECT_ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class Settings:
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = "https://api.openai.com/v1"
    chroma_path: str = "./data/chroma"
    embedding_provider: str = "chroma"  # "chroma" (default model) or "hashing" (offline)
    manual_path: str = "./examples/product_manual.pdf"
    sqlite_path: str = "./data/orders.db"
    relevance_threshold: float = 0.8

    @property
    def has_api_key(self) -> bool:
        return bool(self.openai_api_key.strip())

    @classmethod
    def from_env(cls) -> "Settings":
        _load_dotenv()
        return cls(
            openai_api_key=os.getenv("OPENAI_API_KEY", ""),
            openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            openai_base_url=os.getenv(
                "OPENAI_BASE_URL", "https://api.openai.com/v1"
            ).rstrip("/"),
            chroma_path=os.getenv("CHROMA_PATH", "./data/chroma"),
            embedding_provider=os.getenv("EMBEDDING_PROVIDER", "chroma").lower(),
            manual_path=os.getenv("MANUAL_PATH", "./examples/product_manual.pdf"),
            sqlite_path=os.getenv("SQLITE_PATH", "./data/orders.db"),
            relevance_threshold=float(os.getenv("RELEVANCE_THRESHOLD", "0.8")),
        )
