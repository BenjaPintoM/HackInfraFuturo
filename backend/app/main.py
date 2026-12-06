import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routers.auth import router as auth_router
from app.routers.tickets import router as tickets_router
from app.routers.whatsapp import router as whatsapp_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(
    title="GuardaRed API",
    description="Backend MVP para PodAI / GuardaRed — Centinela Eléctrico",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.app_base_url, "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(tickets_router)
app.include_router(whatsapp_router)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "guardared-backend",
        "demo": settings.demo,
    }
