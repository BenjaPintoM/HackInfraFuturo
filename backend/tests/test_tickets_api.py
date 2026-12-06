"""Tests para los endpoints REST de /api/tickets (issue #7)."""

from __future__ import annotations

import inspect
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.contrato import EstadoTicket, Ticket
from app.main import app
from app.routers import tickets as tickets_router
from app.routers.tickets import MAX_IMAGE_BYTES, subir_foto_despues
from app.services.elevenlabs import get_voice_dispatcher
from app.services.supabase_client import ConcurrentStateError, get_ticket_repo
from app.services.whatsapp import get_whatsapp_notifier

EJEMPLOS_DIR = Path(__file__).resolve().parents[2] / "contracts" / "ejemplos"

def _imagen_real(ext: str) -> bytes:
    """Imagen con textura y luz suficientes para pasar el filtro de calidad (app.ia.prefiltro)."""
    ruido = np.random.default_rng(7).integers(40, 220, size=(320, 320, 3), dtype=np.uint8)
    ok, buf = cv2.imencode(f".{ext}", ruido)
    assert ok
    return buf.tobytes()


FAKE_JPEG = _imagen_real("jpg")
FAKE_PNG = _imagen_real("png")
FAKE_WEBP = _imagen_real("webp")


class InMemoryTicketRepo:
    def __init__(self, tickets: list[Ticket]) -> None:
        self.tickets: dict[int, Ticket] = {t.id: t for t in tickets}
        self.uploads: list[tuple[int, str, str, int]] = []
        self.force_concurrent_conflict = False

    def get_ticket(self, ticket_id: int) -> Ticket | None:
        return self.tickets.get(ticket_id)

    def update_ticket(
        self,
        ticket_id: int,
        fields: dict[str, Any],
        expected_estado: EstadoTicket | None = None,
    ) -> Ticket:
        if self.force_concurrent_conflict:
            raise ConcurrentStateError("Conflicto concurrente simulado")
        current = self.tickets[ticket_id].model_dump()
        if expected_estado is not None and current["estado"] != expected_estado:
            raise ConcurrentStateError(
                f"El ticket #{ticket_id} ya no está en estado '{expected_estado}'."
            )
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
        return f"https://example.supabase.co/storage/v1/object/public/fotos/despues/{ticket_id}.{ext}?v=123456"


def _load_ticket(filename: str) -> Ticket:
    raw = json.loads((EJEMPLOS_DIR / filename).read_text(encoding="utf-8"))
    return Ticket.model_validate(raw)


@pytest.fixture
def repo() -> InMemoryTicketRepo:
    critico = _load_ticket("ticket_critico.json")  # id=42, estado=analizado, empresa_id=None
    recibido = _load_ticket("ticket_recibido.json")
    recibido_data = recibido.model_dump()
    recibido_data["id"] = 10
    recibido = Ticket.model_validate(recibido_data)
    return InMemoryTicketRepo([critico, recibido])


class NoOpVoiceDispatcher:
    def disparar_llamada_despacho(self, ticket: Ticket, to_number: str | None = None):
        return {"triggered": False, "reason": "test"}


class NoOpWhatsAppNotifier:
    def enviar_mensaje(self, to_phone: str, body: str):
        return {"sent": False, "reason": "test"}

    def notificar_vecino_ticket_creado(self, ticket: Ticket):
        return {"sent": False, "reason": "test"}

    def notificar_cuadrilla_despacho(self, ticket: Ticket, to_phone: str | None = None):
        return {"sent": False, "reason": "test"}

    def notificar_vecino_cierre(self, ticket: Ticket):
        return {"sent": False, "reason": "test"}

    def notificar_vecino_descartado(self, ticket: Ticket, motivo: str | None = None):
        return {"sent": False, "reason": "test"}


@pytest.fixture
def client(repo: InMemoryTicketRepo, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "tool_secret", "")
    monkeypatch.setattr(tickets_router, "verificar_y_cerrar", lambda *a, **k: None)
    app.dependency_overrides[get_ticket_repo] = lambda: repo
    app.dependency_overrides[get_voice_dispatcher] = lambda: NoOpVoiceDispatcher()
    app.dependency_overrides[get_whatsapp_notifier] = lambda: NoOpWhatsAppNotifier()
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_subir_foto_despues_es_funcion_sincrona():
    assert not inspect.iscoroutinefunction(subir_foto_despues)


def test_sin_config_supabase_responde_503(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "supabase_url", "")
    monkeypatch.setattr(settings, "supabase_service_role_key", "")
    app.dependency_overrides.clear()
    raw_client = TestClient(app)
    resp = raw_client.get("/api/tickets/1/publico")
    assert resp.status_code == 503


def test_get_ticket_publico_sin_datos_personales(client: TestClient):
    resp = client.get("/api/tickets/42/publico")
    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == 42
    assert data["estado"] == "analizado"
    assert data["riesgo"] == "critico"
    assert data["direccion"] == "Av. Los Aromos 1234, Temuco"
    assert "oficio_url" in data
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


def test_aprobar_despacho_conflicto_concurrente_409(
    client: TestClient, repo: InMemoryTicketRepo
):
    repo.force_concurrent_conflict = True
    resp = client.post("/api/tickets/42/aprobar")
    assert resp.status_code == 409


def test_aceptar_orden_requiere_empresa_id_422(client: TestClient):
    assert client.post("/api/tickets/42/aprobar").status_code == 200
    resp = client.post("/api/tickets/42/aceptar-orden", json={"aceptado": True})
    assert resp.status_code == 422


def test_aceptar_orden_ok_y_rechazo(client: TestClient):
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


def test_aceptar_orden_valida_tool_secret(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "tool_secret", "secreto-demo")
    assert client.post("/api/tickets/42/aprobar", headers={"X-Tool-Secret": "secreto-demo"}).status_code == 200

    # Sin header -> 401
    assert (
        client.post("/api/tickets/42/aceptar-orden", json={"empresa_id": 2}).status_code
        == 401
    )
    # Header incorrecto -> 401
    assert (
        client.post(
            "/api/tickets/42/aceptar-orden",
            json={"empresa_id": 2},
            headers={"X-Tool-Secret": "malo"},
        ).status_code
        == 401
    )
    # Header correcto -> 200
    resp = client.post(
        "/api/tickets/42/aceptar-orden",
        json={"empresa_id": 2},
        headers={"X-Tool-Secret": "secreto-demo"},
    )
    assert resp.status_code == 200
    assert resp.json()["estado"] == "despachado"


def test_aceptar_orden_desde_estado_invalido_409(client: TestClient):
    resp = client.post(
        "/api/tickets/42/aceptar-orden",
        json={"aceptado": True, "empresa_id": 1},
    )
    assert resp.status_code == 409


@pytest.mark.parametrize(
    ("payload", "expected_ext"),
    [
        (FAKE_JPEG, "jpg"),
        (FAKE_PNG, "png"),
        (FAKE_WEBP, "webp"),
    ],
)
def test_subir_foto_despues_ok_por_magic_bytes(
    client: TestClient,
    repo: InMemoryTicketRepo,
    payload: bytes,
    expected_ext: str,
):
    assert client.post("/api/tickets/42/aprobar").status_code == 200
    assert (
        client.post("/api/tickets/42/aceptar-orden", json={"empresa_id": 1}).status_code
        == 200
    )

    resp = client.post(
        "/api/tickets/42/foto-despues",
        files={"file": ("despues.bin", payload, "application/octet-stream")},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["estado"] == "despachado"
    assert f"/fotos/despues/42.{expected_ext}?v=" in data["foto_despues_url"]
    assert len(repo.uploads) == 1


def test_subir_foto_despues_estado_invalido_409(client: TestClient):
    resp = client.post(
        "/api/tickets/42/foto-despues",
        files={"file": ("despues.jpg", FAKE_JPEG, "image/jpeg")},
    )
    assert resp.status_code == 409


def test_subir_foto_despues_magic_bytes_invalidos_400(client: TestClient):
    assert client.post("/api/tickets/42/aprobar").status_code == 200
    assert (
        client.post("/api/tickets/42/aceptar-orden", json={"empresa_id": 1}).status_code
        == 200
    )

    # Dice ser image/jpeg pero contiene texto plano
    resp = client.post(
        "/api/tickets/42/foto-despues",
        files={"file": ("falso.jpg", b"no soy una imagen", "image/jpeg")},
    )
    assert resp.status_code == 400


def test_subir_foto_despues_vacia_400(client: TestClient):
    assert client.post("/api/tickets/42/aprobar").status_code == 200
    assert (
        client.post("/api/tickets/42/aceptar-orden", json={"empresa_id": 1}).status_code
        == 200
    )

    resp = client.post(
        "/api/tickets/42/foto-despues",
        files={"file": ("despues.png", b"", "image/png")},
    )
    assert resp.status_code == 400


def test_subir_foto_despues_supera_limite_413(client: TestClient):
    assert client.post("/api/tickets/42/aprobar").status_code == 200
    assert (
        client.post("/api/tickets/42/aceptar-orden", json={"empresa_id": 1}).status_code
        == 200
    )

    oversized = FAKE_JPEG + (b"0" * MAX_IMAGE_BYTES)
    resp = client.post(
        "/api/tickets/42/foto-despues",
        files={"file": ("grande.jpg", oversized, "image/jpeg")},
    )
    assert resp.status_code == 413


def test_subir_foto_despues_programa_verificacion_cierre(
    client: TestClient,
    repo: InMemoryTicketRepo,
    monkeypatch: pytest.MonkeyPatch,
):
    llamadas: list[tuple[int, Any, Any]] = []

    def fake_verificar_y_cerrar(ticket_id: int, *, repo: Any, whatsapp: Any):
        llamadas.append((ticket_id, repo, whatsapp))
        return None

    monkeypatch.setattr(tickets_router, "verificar_y_cerrar", fake_verificar_y_cerrar)

    assert client.post("/api/tickets/42/aprobar").status_code == 200
    assert (
        client.post("/api/tickets/42/aceptar-orden", json={"empresa_id": 1}).status_code
        == 200
    )

    resp = client.post(
        "/api/tickets/42/foto-despues",
        files={"file": ("despues.jpg", FAKE_JPEG, "image/jpeg")},
    )
    assert resp.status_code == 200
    assert resp.json()["estado"] == "despachado"
    assert len(llamadas) == 1
    ticket_id_llamado, repo_llamado, whatsapp_llamado = llamadas[0]
    assert ticket_id_llamado == 42
    assert repo_llamado is repo
    assert isinstance(whatsapp_llamado, NoOpWhatsAppNotifier)


# --- POST /api/tickets/{id}/oficio (#15) ----------------------------------


def _cerrar(repo: InMemoryTicketRepo, ticket_id: int = 42) -> None:
    repo.tickets[ticket_id] = repo.tickets[ticket_id].model_copy(update={"estado": "cerrado"})


def test_regenerar_oficio_ok(client: TestClient, repo: InMemoryTicketRepo, monkeypatch: pytest.MonkeyPatch):
    _cerrar(repo)
    llamadas: list[int] = []

    def fake_emitir(ticket_id: int, *, repo: Any) -> Ticket:
        llamadas.append(ticket_id)
        return repo.update_ticket(ticket_id, {"oficio_url": "https://x/oficios/42.pdf?v=1"})

    monkeypatch.setattr(tickets_router, "emitir_oficio", fake_emitir)
    resp = client.post("/api/tickets/42/oficio")
    assert resp.status_code == 200
    assert resp.json()["oficio_url"] == "https://x/oficios/42.pdf?v=1"
    assert llamadas == [42]


def test_regenerar_oficio_no_cerrado_409(client: TestClient):
    # Sin parchar emitir_oficio: la validación de estado corta antes de llamar a la IA.
    resp = client.post("/api/tickets/42/oficio")
    assert resp.status_code == 409
    assert "cerrarse" in resp.json()["detail"]


def test_regenerar_oficio_404(client: TestClient):
    assert client.post("/api/tickets/999/oficio").status_code == 404


def test_regenerar_oficio_falla_502(client: TestClient, repo: InMemoryTicketRepo, monkeypatch: pytest.MonkeyPatch):
    from app.services.oficio import ErrorOficio

    _cerrar(repo)

    def fake_emitir(ticket_id: int, *, repo: Any) -> Ticket:
        raise ErrorOficio("Storage caído")

    monkeypatch.setattr(tickets_router, "emitir_oficio", fake_emitir)
    resp = client.post("/api/tickets/42/oficio")
    assert resp.status_code == 502
    assert "Storage caído" in resp.json()["detail"]


def test_regenerar_oficio_valida_tool_secret(client: TestClient, repo: InMemoryTicketRepo, monkeypatch: pytest.MonkeyPatch):
    _cerrar(repo)
    monkeypatch.setattr(settings, "tool_secret", "secreto-demo")
    monkeypatch.setattr(tickets_router, "emitir_oficio", lambda ticket_id, *, repo: repo.get_ticket(ticket_id))
    assert client.post("/api/tickets/42/oficio").status_code == 401
    ok = client.post("/api/tickets/42/oficio", headers={"X-Tool-Secret": "secreto-demo"})
    assert ok.status_code == 200


# --- Respaldo web si falla la llamada (#51) --------------------------------


class VerificadorFalso:
    """Tokens de prueba → usuarios con rol (sin Supabase)."""

    def __init__(self) -> None:
        from app.services.sesion import Usuario

        self.usuarios = {
            "tok-jefe": Usuario("u1", "jefe@demo.cl", "jefe_cuadrilla", None, 1),
            "tok-admin": Usuario("u2", "admin@demo.cl", "admin_municipal", 1, None),
            "tok-operario": Usuario("u3", "op@demo.cl", "operario_poda", None, 1),
            "tok-admin-otra": Usuario("u4", "admin2@demo.cl", "admin_municipal", 2, None),
            "tok-operario-otra": Usuario("u5", "op2@demo.cl", "operario_poda", None, 2),
        }

    def usuario(self, token: str):
        return self.usuarios.get(token)


@pytest.fixture
def con_sesion(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    from app.services.sesion import get_verificador_sesion

    monkeypatch.setattr(settings, "tool_secret", "secreto-demo")  # producción: sin header no pasa
    app.dependency_overrides[get_verificador_sesion] = lambda: VerificadorFalso()
    return client


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_jefe_acepta_orden_desde_la_web_con_su_empresa(con_sesion: TestClient, repo: InMemoryTicketRepo):
    assert con_sesion.post("/api/tickets/42/aprobar", headers=_bearer("tok-admin")).status_code == 200
    resp = con_sesion.post("/api/tickets/42/aceptar-orden", json={"aceptado": True}, headers=_bearer("tok-jefe"))
    assert resp.status_code == 200
    assert resp.json()["estado"] == "despachado"
    assert resp.json()["empresa_id"] == 1  # la del perfil del jefe


def test_jefe_no_puede_aceptar_para_otra_empresa(con_sesion: TestClient):
    con_sesion.post("/api/tickets/42/aprobar", headers=_bearer("tok-admin"))
    resp = con_sesion.post("/api/tickets/42/aceptar-orden", json={"empresa_id": 9}, headers=_bearer("tok-jefe"))
    assert resp.status_code == 403


@pytest.mark.parametrize(("headers", "esperado"), [
    ({"Authorization": "Bearer tok-operario"}, 403),
    ({"Authorization": "Bearer tok-admin"}, 403),
    ({"Authorization": "Bearer vencido"}, 401),
    ({}, 401),
])
def test_aceptar_orden_web_rechaza_roles_y_sesiones_invalidas(con_sesion: TestClient, headers: dict, esperado: int):
    con_sesion.post("/api/tickets/42/aprobar", headers=_bearer("tok-admin"))
    assert con_sesion.post("/api/tickets/42/aceptar-orden", json={"empresa_id": 1}, headers=headers).status_code == esperado


def test_agente_de_voz_sigue_aceptando_con_tool_secret(con_sesion: TestClient):
    con_sesion.post("/api/tickets/42/aprobar", headers=_bearer("tok-admin"))
    resp = con_sesion.post("/api/tickets/42/aceptar-orden", json={"empresa_id": 2}, headers={"X-Tool-Secret": "secreto-demo"})
    assert resp.status_code == 200 and resp.json()["empresa_id"] == 2


def test_admin_reintenta_llamada_desde_el_dashboard(con_sesion: TestClient):
    con_sesion.post("/api/tickets/42/aprobar", headers=_bearer("tok-admin"))
    assert con_sesion.post("/api/tickets/42/llamar", headers=_bearer("tok-admin")).status_code == 200
    assert con_sesion.post("/api/tickets/42/llamar", headers=_bearer("tok-jefe")).status_code == 403
    assert con_sesion.post("/api/tickets/42/llamar").status_code == 401


# --- Sesión en aprobar y foto del después (#58) ----------------------------

FOTO_JPEG = FAKE_JPEG


def _foto(client: TestClient, headers: dict[str, str]):
    return client.post(
        "/api/tickets/42/foto-despues",
        files={"file": ("despues.jpg", FOTO_JPEG, "image/jpeg")},
        headers=headers,
    )


@pytest.mark.parametrize(("headers", "esperado"), [
    ({}, 401),
    ({"Authorization": "Bearer vencido"}, 401),
    ({"Authorization": "Bearer tok-jefe"}, 403),
    ({"Authorization": "Bearer tok-operario"}, 403),
    ({"Authorization": "Bearer tok-admin-otra"}, 403),  # admin de otra comuna
    ({"X-Tool-Secret": "otro"}, 401),
])
def test_aprobar_exige_sesion_municipal_de_la_comuna(con_sesion: TestClient, repo: InMemoryTicketRepo, headers: dict, esperado: int):
    assert con_sesion.post("/api/tickets/42/aprobar", headers=headers).status_code == esperado
    assert repo.tickets[42].estado == "analizado"


@pytest.mark.parametrize("headers", [{"Authorization": "Bearer tok-admin"}, {"X-Tool-Secret": "secreto-demo"}])
def test_aprobar_con_admin_o_tool_secret(con_sesion: TestClient, headers: dict):
    resp = con_sesion.post("/api/tickets/42/aprobar", headers=headers)
    assert resp.status_code == 200 and resp.json()["estado"] == "aprobado"


def _despachar(client: TestClient) -> None:
    assert client.post("/api/tickets/42/aprobar", headers=_bearer("tok-admin")).status_code == 200
    assert client.post("/api/tickets/42/aceptar-orden", json={"aceptado": True}, headers=_bearer("tok-jefe")).status_code == 200


@pytest.mark.parametrize(("headers", "esperado"), [
    ({}, 401),
    ({"Authorization": "Bearer vencido"}, 401),
    ({"Authorization": "Bearer tok-admin"}, 403),
    ({"Authorization": "Bearer tok-operario-otra"}, 403),  # cuadrilla de otra empresa
])
def test_foto_despues_exige_cuadrilla_de_la_empresa(con_sesion: TestClient, repo: InMemoryTicketRepo, headers: dict, esperado: int):
    _despachar(con_sesion)
    assert _foto(con_sesion, headers).status_code == esperado
    assert repo.uploads == []


@pytest.mark.parametrize("token", ["tok-jefe", "tok-operario"])
def test_foto_despues_con_cuadrilla_de_la_empresa(con_sesion: TestClient, repo: InMemoryTicketRepo, token: str):
    _despachar(con_sesion)
    resp = _foto(con_sesion, _bearer(token))
    assert resp.status_code == 200
    assert len(repo.uploads) == 1


# --- Filtro previo de la foto del después -----------------------------------

def test_foto_despues_inservible_se_rechaza_sin_guardarla(client: TestClient, repo: InMemoryTicketRepo):
    assert client.post("/api/tickets/42/aprobar").status_code == 200
    assert client.post("/api/tickets/42/aceptar-orden", json={"empresa_id": 1}).status_code == 200
    _, buf = cv2.imencode(".jpg", np.zeros((320, 320, 3), np.uint8))
    resp = client.post("/api/tickets/42/foto-despues", files={"file": ("d.jpg", buf.tobytes(), "image/jpeg")})
    assert resp.status_code == 422 and "muy oscura" in resp.json()["detail"]
    assert repo.uploads == []


def test_foto_despues_inadecuada_se_rechaza_sin_guardarla(
    client: TestClient, repo: InMemoryTicketRepo, monkeypatch: pytest.MonkeyPatch
):
    from app.ia import prefiltro

    monkeypatch.setattr(prefiltro, "revisar_contenido", lambda *a, **k: prefiltro.RevisionContenido(
        apta=False, categoria="no_es_fotografia", motivo="captura de pantalla"))
    assert client.post("/api/tickets/42/aprobar").status_code == 200
    assert client.post("/api/tickets/42/aceptar-orden", json={"empresa_id": 1}).status_code == 200
    resp = client.post("/api/tickets/42/foto-despues", files={"file": ("d.jpg", FAKE_JPEG, "image/jpeg")})
    assert resp.status_code == 422 and "captura de pantalla" in resp.json()["detail"]
    assert repo.uploads == [] and repo.tickets[42].estado == "despachado"
