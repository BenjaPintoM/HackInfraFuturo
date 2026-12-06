"""Tests para configuración CORS y contrato de despliegue del backend (#53)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app, construir_origenes_cors


def test_construir_origenes_cors_normaliza_trailing_slash_y_duplicados() -> None:
    origenes = construir_origenes_cors(
        "https://guardared.vercel.app/",
        " https://preview.vercel.app/ , https://guardared.vercel.app , http://localhost:3000/ ",
    )
    assert origenes == [
        "https://guardared.vercel.app",
        "https://preview.vercel.app",
        "http://localhost:3000",
    ]


def test_construir_origenes_cors_ignora_vacios() -> None:
    origenes = construir_origenes_cors("http://localhost:3000", " , , ")
    assert origenes == ["http://localhost:3000"]


def test_health_y_cors_preflight_localhost() -> None:
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"

    pre = client.options(
        "/health",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert pre.status_code == 200
    assert pre.headers.get("access-control-allow-origin") == "http://localhost:3000"
