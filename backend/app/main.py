"""FastAPI entry point. Every route lives under /api so the frontend can proxy one prefix."""

from fastapi import APIRouter, FastAPI

app = FastAPI(title="Chess Coach API", version="0.1.0")
api = APIRouter(prefix="/api")


@api.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(api)
