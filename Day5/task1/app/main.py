from fastapi import FastAPI

from app.routers.chat import router as chat_router
from app.routers.documents import router as documents_router
from app.routers.email import router as email_router

app = FastAPI(title="Integrated AI Assistant")
app.include_router(documents_router)
app.include_router(chat_router)
app.include_router(email_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
