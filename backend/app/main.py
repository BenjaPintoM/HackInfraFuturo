import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routers.auth import router as auth_router
from app.routers.tickets import router as tickets_router
from app.routers.vecinos import router as vecinos_router
from app.routers.whatsapp import router as whatsapp_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(
    title="GuardaRed API",
    description="Backend MVP para PodAI / GuardaRed — Centinela Eléctrico",
    version="0.1.0",
)

def construir_origenes_cors(app_base_url: str, cors_origins: str = "") -> list[str]:
    """Devuelve los orígenes CORS normalizados (sin `/` final ni duplicados)."""
    candidatos = [
        app_base_url,
        *cors_origins.split(","),
        "http://localhost:3000",
    ]
    origenes: list[str] = []
    for raw in candidatos:
        limpio = raw.strip().rstrip("/")
        if limpio and limpio not in origenes:
            origenes.append(limpio)
    return origenes


app.add_middleware(
    CORSMiddleware,
    allow_origins=construir_origenes_cors(settings.app_base_url, settings.cors_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(tickets_router)
app.include_router(vecinos_router)
app.include_router(whatsapp_router)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "guardared-backend",
        "demo": settings.demo,
    }
