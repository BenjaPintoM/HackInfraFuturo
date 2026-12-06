"""Tests para los endpoints REST de /api/tickets (issue #7)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.contrato import Ticket
from app.main import app
from app.services.supabase_client import get_ticket_repo

EJEMPLOS_DIR = Path(__file__).resolve().parents[2] / "contracts" / "ejemplos"


class InMemoryTicketRepo:
    def __init__(self, tickets: list[Ticket]) -> None:
        self.tickets: dict[int, Ticket] = {t.id: t for t in tickets}
        self.uploads: list[tuple[int, str, str, int]] = []

    def get_ticket(self, ticket_id: int) -> Ticket | None:
        return self.tickets.get(ticket_id)

    def update_ticket(self, ticket_id: int, fields: dict[str, Any]) -> Ticket:
        current = self.tickets[ticket_id].model_dump()
        current.update(fields)
        current["updated_at"] = datetime.now(timezone.utc)
        updated = Ticket.model_validate(current)
        self.tickets[ticket_id] = updated
        return updated

    def upload_foto_despues(
        self,
        ticket_id: int,
        content: bytes,
        content_type: str,
        ext: str,
    ) -> str:
        self.uploads.append((ticket_id, content_type, ext, len(content)))
        return f"https://example.supabase.co/storage/v1/object/public/fotos/despues/{ticket_id}.{ext}"


def _load_ticket(filename: str) -> Ticket:
    raw = json.loads((EJEMPLOS_DIR / filename).read_text(encoding="utf-8"))
    return Ticket.model_validate(raw)


@pytest.fixture
def repo() -> InMemoryTicketRepo:
    critico = _load_ticket("ticket_critico.json")  # id=42, estado=analizado
    recibido = _load_ticket("ticket_recibido.json")
    recibido_data = recibido.model_dump()
    recibido_data["id"] = 10
    recibido = Ticket.model_validate(recibido_data)
    return InMemoryTicketRepo([critico, recibido])


@pytest.fixture
def client(repo: InMemoryTicketRepo):
    app.dependency_overrides[get_ticket_repo] = lambda: repo
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_get_ticket_publico_sin_datos_personales(client: TestClient):
    resp = client.get("/api/tickets/42/publico")
    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == 42
    assert data["estado"] == "analizado"
    assert data["riesgo"] == "critico"
    assert data["direccion"] == "Av. Los Aromos 1234, Temuco"
    assert "reporter_phone" not in data
    assert "analisis" not in data
    assert "clima" not in data


def test_get_ticket_publico_404(client: TestClient):
    resp = client.get("/api/tickets/9999/publico")
    assert resp.status_code == 404


def test_aprobar_despacho_ok(client: TestClient):
    resp = client.post("/api/tickets/42/aprobar")
    assert resp.status_code == 200
    assert resp.json()["estado"] == "aprobado"


def test_aprobar_despacho_transicion_invalida_409(client: TestClient):
    resp = client.post("/api/tickets/10/aprobar")
    assert resp.status_code == 409


def test_aceptar_orden_ok_y_rechazo(client: TestClient):
    # Primero aprobar
    assert client.post("/api/tickets/42/aprobar").status_code == 200

    # Si rechaza, sigue en aprobado
    resp_rej = client.post("/api/tickets/42/aceptar-orden", json={"aceptado": False})
    assert resp_rej.status_code == 200
    assert resp_rej.json()["estado"] == "aprobado"

    # Si acepta, pasa a despachado y asigna empresa_id
    resp_ok = client.post(
        "/api/tickets/42/aceptar-orden",
        json={"aceptado": True, "empresa_id": 3},
    )
    assert resp_ok.status_code == 200
    body = resp_ok.json()
    assert body["estado"] == "despachado"
    assert body["empresa_id"] == 3


def test_aceptar_orden_desde_estado_invalido_409(client: TestClient):
    resp = client.post("/api/tickets/42/aceptar-orden", json={"aceptado": True})
    assert resp.status_code == 409


def test_subir_foto_despues_ok(client: TestClient, repo: InMemoryTicketRepo):
    assert client.post("/api/tickets/42/aprobar").status_code == 200
    assert client.post("/api/tickets/42/aceptar-orden", json={}).status_code == 200

    resp = client.post(
        "/api/tickets/42/foto-despues",
        files={"file": ("despues.jpg", b"\xff\xd8\xff\xe0fake-jpeg", "image/jpeg")},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["estado"] == "despachado"
    assert data["foto_despues_url"].endswith("/fotos/despues/42.jpg")
    assert len(repo.uploads) == 1


def test_subir_foto_despues_estado_invalido_409(client: TestClient):
    resp = client.post(
        "/api/tickets/42/foto-despues",
        files={"file": ("despues.jpg", b"\xff\xd8\xff\xe0fake-jpeg", "image/jpeg")},
    )
    assert resp.status_code == 409


def test_subir_foto_despues_formato_invalido_400(client: TestClient):
    assert client.post("/api/tickets/42/aprobar").status_code == 200
    assert client.post("/api/tickets/42/aceptar-orden", json={}).status_code == 200

    resp = client.post(
        "/api/tickets/42/foto-despues",
        files={"file": ("doc.txt", b"hola", "text/plain")},
    )
    assert resp.status_code == 400


def test_subir_foto_despues_vacia_400(client: TestClient):
    assert client.post("/api/tickets/42/aprobar").status_code == 200
    assert client.post("/api/tickets/42/aceptar-orden", json={}).status_code == 200

    resp = client.post(
        "/api/tickets/42/foto-despues",
        files={"file": ("despues.png", b"", "image/png")},
    )
    assert resp.status_code == 400
