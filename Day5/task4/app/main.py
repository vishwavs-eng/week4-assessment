from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import Settings
from app.routers.chat import router as chat_router
from app.routers.documents import router as documents_router
from app.routers.email import router as email_router

STATIC_DIR = Path(__file__).parent / "static"

settings = Settings.from_env()

app = FastAPI(title="Integrated AI Assistant")

# CORS: only the explicit origins in CORS_ORIGINS (localhost dev origins by
# default). Never allow every origin ("*") in production — set CORS_ORIGINS
# to the real frontend origin, e.g. https://app.example.com
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)

app.include_router(documents_router)
app.include_router(chat_router)
app.include_router(email_router)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def chat_page() -> FileResponse:
    """Serve the plain HTML+JS chat frontend."""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
