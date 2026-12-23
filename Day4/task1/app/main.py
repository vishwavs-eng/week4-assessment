from fastapi import FastAPI

from app.routers.documents import router as documents_router

app = FastAPI(title="Integrated AI Assistant")
app.include_router(documents_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
