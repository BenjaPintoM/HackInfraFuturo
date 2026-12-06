"""Tests para reintento de análisis de tickets en 'recibido' y límite de media (#59)."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.config import settings
from app.contrato import Ticket
from app.main import app
from app.routers.tickets import _get_reportes_repo_dep, get_analizador_ticket
from app.services import ingesta_whatsapp as ing
from app.services.ingesta_whatsapp import (
    MSG_ANALISIS_DEMORADO,
    MSG_VIDEO_MUY_GRANDE,
    analizar_ticket,
    borrar_video_ticket,
    clave_video_ticket,
    guardar_video_ticket,
    obtener_media_id_ticket,
)
from app.services.reportes import Pendiente
from app.services.sesion import Usuario, get_verificador_sesion
from app.services.supabase_client import get_ticket_repo
from app.services.whatsapp import MediaDemasiadoGrandeError, MetaWhatsAppService

EJEMPLOS_DIR = Path(__file__).resolve().parents[2] / "contracts" / "ejemplos"
AHORA = datetime.now(timezone.utc)


class _RepoReportesMemoria:
    def __init__(self) -> None:
        self.filas: dict[str, Pendiente] = {}

    def obtener(self, phone: str) -> Pendiente | None:
        return self.filas.get(phone)

    def guardar(self, phone: str, campos: dict[str, Any]) -> Pendiente:
        actual = self.filas.get(phone) or Pendiente(phone=phone, expires_at=AHORA + timedelta(minutes=10))
        self.filas[phone] = replace(actual, **campos)
        return self.filas[phone]

    def borrar(self, phone: str) -> None:
        self.filas.pop(phone, None)

    def crear_ticket(self, campos: dict[str, Any]) -> Ticket:  # pragma: no cover
        raise NotImplementedError


class _RepoTicketsMemoria:
    def __init__(self, tickets: list[Ticket]) -> None:
        self.tickets = {t.id: t for t in tickets}

    def get_ticket(self, ticket_id: int) -> Ticket | None:
        return self.tickets.get(ticket_id)


class _VerificadorFalso:
    def __init__(self, usuarios: dict[str, Usuario]) -> None:
        self._usuarios = usuarios

    def usuario(self, token: str) -> Usuario | None:
        return self._usuarios.get(token)


def _cargar_ticket(nombre: str, ticket_id: int | None = None) -> Ticket:
    raw = json.loads((EJEMPLOS_DIR / nombre).read_text(encoding="utf-8"))
    if ticket_id is not None:
        raw["id"] = ticket_id
    return Ticket.model_validate(raw)


# --- Límite de tamaño en descarga de media de Meta ---


@respx.mock
def test_descargar_media_acepta_archivo_dentro_del_limite() -> None:
    svc = MetaWhatsAppService(token="tok", phone_number_id="123", graph_version="v25.0")
    respx.get("https://graph.facebook.com/v25.0/MED1").mock(
        return_value=httpx.Response(
            200,
            json={"url": "https://cdn.meta.test/video.mp4", "mime_type": "video/mp4", "file_size": 10},
        )
    )
    respx.get("https://cdn.meta.test/video.mp4").mock(
        return_value=httpx.Response(200, content=b"0123456789")
    )

    data, mime = svc.descargar_media("MED1", max_bytes=16)
    assert data == b"0123456789"
    assert mime == "video/mp4"


@respx.mock
def test_descargar_media_rechaza_file_size_excedido_sin_descargar() -> None:
    svc = MetaWhatsAppService(token="tok", phone_number_id="123", graph_version="v25.0")
    respx.get("https://graph.facebook.com/v25.0/MED_BIG").mock(
        return_value=httpx.Response(
            200,
            json={"url": "https://cdn.meta.test/big.mp4", "mime_type": "video/mp4", "file_size": 100},
        )
    )
    descarga = respx.get("https://cdn.meta.test/big.mp4").mock(
        return_value=httpx.Response(200, content=b"x" * 100)
    )

    with pytest.raises(MediaDemasiadoGrandeError):
        svc.descargar_media("MED_BIG", max_bytes=32)

    assert not descarga.called


@respx.mock
def test_descargar_media_rechaza_content_length_excedido() -> None:
    svc = MetaWhatsAppService(token="tok", phone_number_id="123", graph_version="v25.0")
    respx.get("https://graph.facebook.com/v25.0/MED_CL").mock(
        return_value=httpx.Response(
            200,
            json={"url": "https://cdn.meta.test/cl.mp4", "mime_type": "video/mp4"},
        )
    )
    respx.get("https://cdn.meta.test/cl.mp4").mock(
        return_value=httpx.Response(200, content=b"x" * 64, headers={"Content-Length": "64"})
    )

    with pytest.raises(MediaDemasiadoGrandeError):
        svc.descargar_media("MED_CL", max_bytes=32)


@respx.mock
def test_descargar_media_rechaza_stream_sin_content_length_si_excede() -> None:
    svc = MetaWhatsAppService(token="tok", phone_number_id="123", graph_version="v25.0")
    respx.get("https://graph.facebook.com/v25.0/MED_STREAM").mock(
        return_value=httpx.Response(
            200,
            json={"url": "https://cdn.meta.test/stream.mp4", "mime_type": "video/mp4"},
        )
    )

    def _chunks():
        yield b"a" * 20
        yield b"b" * 20

    respx.get("https://cdn.meta.test/stream.mp4").mock(
        return_value=httpx.Response(200, stream=_chunks())
    )

    with pytest.raises(MediaDemasiadoGrandeError):
        svc.descargar_media("MED_STREAM", max_bytes=32)


# --- Persistencia y limpieza de la referencia de video ---


def test_guardar_obtener_y_borrar_video_ticket() -> None:
    repo = _RepoReportesMemoria()
    assert obtener_media_id_ticket(repo, 99) is None

    guardar_video_ticket(repo, 99, "MEDIA_99")
    assert obtener_media_id_ticket(repo, 99) == "MEDIA_99"

    # Referencia vencida devuelve None
    repo.filas[clave_video_ticket(99)] = replace(
        repo.filas[clave_video_ticket(99)],
        expires_at=AHORA - timedelta(seconds=5),
    )
    assert obtener_media_id_ticket(repo, 99) is None

    borrar_video_ticket(repo, 99)
    assert clave_video_ticket(99) not in repo.filas


def test_analizar_ticket_borra_referencia_si_tiene_exito(monkeypatch: pytest.MonkeyPatch) -> None:
    repo = _RepoReportesMemoria()
    ticket = _cargar_ticket("ticket_recibido.json", ticket_id=10)
    guardar_video_ticket(repo, ticket.id, "MED_OK")

    class _WaOk:
        def descargar_media(self, media_id: str):
            return b"fake-mp4", "video/mp4"

        def enviar_mensaje(self, to: str, body: str):
            raise AssertionError("No debe enviar mensaje de demora si tuvo éxito")

    from app.ia import pipeline
    from app.services import whatsapp as wa_mod

    monkeypatch.setattr(wa_mod, "MetaWhatsAppService", lambda: _WaOk())
    monkeypatch.setattr(pipeline, "crear_cliente_supabase", lambda: object())
    monkeypatch.setattr(pipeline, "procesar_ticket", lambda *a, **kw: None)

    analizar_ticket(ticket, "MED_OK", reportes=repo)
    assert obtener_media_id_ticket(repo, ticket.id) is None


def test_analizar_ticket_conserva_referencia_si_falla_y_respeta_notificar_demora(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = _RepoReportesMemoria()
    ticket = _cargar_ticket("ticket_recibido.json", ticket_id=11)
    guardar_video_ticket(repo, ticket.id, "MED_FAIL")
    mensajes: list[str] = []

    class _WaFalla:
        def descargar_media(self, media_id: str):
            raise RuntimeError("IA caída")

        def enviar_mensaje(self, to: str, body: str):
            mensajes.append(body)

    from app.services import whatsapp as wa_mod

    monkeypatch.setattr(wa_mod, "MetaWhatsAppService", lambda: _WaFalla())

    # Primer intento: avisa al vecino y conserva referencia
    analizar_ticket(ticket, "MED_FAIL", reportes=repo, notificar_demora=True)
    assert obtener_media_id_ticket(repo, ticket.id) == "MED_FAIL"
    assert mensajes == [MSG_ANALISIS_DEMORADO.format(id=11)]

    # Reintento manual: no vuelve a spamear al vecino si falla de nuevo
    analizar_ticket(ticket, "MED_FAIL", reportes=repo, notificar_demora=False)
    assert obtener_media_id_ticket(repo, ticket.id) == "MED_FAIL"
    assert len(mensajes) == 1


def test_analizar_ticket_notifica_si_video_supera_limite(monkeypatch: pytest.MonkeyPatch) -> None:
    repo = _RepoReportesMemoria()
    ticket = _cargar_ticket("ticket_recibido.json", ticket_id=12)
    mensajes: list[str] = []

    class _WaGrande:
        def descargar_media(self, media_id: str):
            raise MediaDemasiadoGrandeError("Demasiado grande")

        def enviar_mensaje(self, to: str, body: str):
            mensajes.append(body)

    from app.services import whatsapp as wa_mod

    monkeypatch.setattr(wa_mod, "MetaWhatsAppService", lambda: _WaGrande())

    analizar_ticket(ticket, "MED_HUGE", reportes=repo, notificar_demora=True)
    assert mensajes == [MSG_VIDEO_MUY_GRANDE.format(id=12)]


# --- Endpoint POST /api/tickets/{id}/analizar ---


@pytest.fixture
def cliente_reintento(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "tool_secret", "secreto-test")
    recibido = _cargar_ticket("ticket_recibido.json", ticket_id=10)
    recibido_sin_video = _cargar_ticket("ticket_recibido.json", ticket_id=11)
    analizado = _cargar_ticket("ticket_critico.json", ticket_id=42)

    ticket_repo = _RepoTicketsMemoria([recibido, recibido_sin_video, analizado])
    reportes_repo = _RepoReportesMemoria()
    guardar_video_ticket(reportes_repo, 10, "MED_10")

    encolados: list[tuple[int, str, bool]] = []

    def _fake_analizador(ticket: Ticket, media_id: str, *, reportes=None, notificar_demora=True):
        encolados.append((ticket.id, media_id, notificar_demora))

    verificador = _VerificadorFalso(
        {
            "tok-admin": Usuario(id="u1", email="muni@guardared.demo", role="admin_municipal", comuna_id=1, empresa_id=None),
            "tok-inspector": Usuario(id="u2", email="insp@guardared.demo", role="inspector_municipal", comuna_id=1, empresa_id=None),
            "tok-jefe": Usuario(id="u3", email="jefe@guardared.demo", role="jefe_cuadrilla", comuna_id=1, empresa_id=1),
        }
    )

    app.dependency_overrides[get_ticket_repo] = lambda: ticket_repo
    app.dependency_overrides[_get_reportes_repo_dep] = lambda: reportes_repo
    app.dependency_overrides[get_analizador_ticket] = lambda: _fake_analizador
    app.dependency_overrides[get_verificador_sesion] = lambda: verificador

    try:
        yield TestClient(app), encolados
    finally:
        app.dependency_overrides.clear()


def test_reintentar_analisis_exige_autenticacion_y_rol_municipal(cliente_reintento) -> None:
    client, encolados = cliente_reintento

    assert client.post("/api/tickets/10/analizar").status_code == 401
    assert (
        client.post(
            "/api/tickets/10/analizar",
            headers={"Authorization": "Bearer tok-jefe"},
        ).status_code
        == 403
    )
    assert encolados == []


def test_reintentar_analisis_202_con_rol_municipal_y_tool_secret(cliente_reintento) -> None:
    client, encolados = cliente_reintento

    resp_admin = client.post(
        "/api/tickets/10/analizar",
        headers={"Authorization": "Bearer tok-admin"},
    )
    assert resp_admin.status_code == 202
    assert resp_admin.json() == {"ticket_id": 10, "queued": True, "estado": "recibido"}

    resp_insp = client.post(
        "/api/tickets/10/analizar",
        headers={"Authorization": "Bearer tok-inspector"},
    )
    assert resp_insp.status_code == 202

    resp_tool = client.post(
        "/api/tickets/10/analizar",
        headers={"X-Tool-Secret": "secreto-test"},
    )
    assert resp_tool.status_code == 202

    assert encolados == [
        (10, "MED_10", False),
        (10, "MED_10", False),
        (10, "MED_10", False),
    ]


def test_reintentar_analisis_errores_404_y_409(cliente_reintento) -> None:
    client, encolados = cliente_reintento
    headers = {"Authorization": "Bearer tok-admin"}

    # Ticket inexistente -> 404
    assert client.post("/api/tickets/999/analizar", headers=headers).status_code == 404

    # Ticket ya analizado -> 409
    resp_estado = client.post("/api/tickets/42/analizar", headers=headers)
    assert resp_estado.status_code == 409
    assert "recibido" in resp_estado.json()["detail"]

    # Ticket en recibido sin video guardado -> 409
    resp_sin_video = client.post("/api/tickets/11/analizar", headers=headers)
    assert resp_sin_video.status_code == 409
    assert "video" in resp_sin_video.json()["detail"].lower()

    assert encolados == []
