"""Tests para mensajes salientes de WhatsApp: Twilio y Meta Cloud API (#17, #3)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.config import settings
from app.contrato import Ticket
from app.ia import pipeline
from app.ia.frames import Fotograma
from app.ia.vision import ErrorVision
from app.main import app
from app.services.elevenlabs import get_voice_dispatcher
from app.services.supabase_client import get_ticket_repo
from app.services.whatsapp import (
    MetaWhatsAppService,
    TwilioWhatsAppService,
    build_google_maps_url,
    format_whatsapp_number,
    get_whatsapp_notifier,
    mask_phone,
    mensaje_cuadrilla_despacho,
    mensaje_vecino_cierre,
    mensaje_vecino_descartado,
    mensaje_vecino_ticket_creado,
)
from tests.test_tickets_api import InMemoryTicketRepo, NoOpVoiceDispatcher

EJEMPLOS_DIR = Path(__file__).resolve().parents[2] / "contracts" / "ejemplos"


def _load_ticket(filename: str) -> Ticket:
    raw = json.loads((EJEMPLOS_DIR / filename).read_text(encoding="utf-8"))
    return Ticket.model_validate(raw)


class FakeWhatsAppNotifier:
    def __init__(self) -> None:
        self.cuadrilla_calls: list[int] = []
        self.vecino_creado_calls: list[int] = []
        self.vecino_descartado_calls: list[tuple[int, str | None]] = []

    def enviar_mensaje(self, to_phone: str, body: str) -> dict[str, Any]:
        return {"sent": True}

    def notificar_vecino_ticket_creado(self, ticket: Ticket) -> dict[str, Any]:
        self.vecino_creado_calls.append(ticket.id)
        return {"sent": True}

    def notificar_cuadrilla_despacho(
        self,
        ticket: Ticket,
        to_phone: str | None = None,
    ) -> dict[str, Any]:
        self.cuadrilla_calls.append(ticket.id)
        return {"sent": True, "sid": "SM_demo"}

    def notificar_vecino_cierre(self, ticket: Ticket) -> dict[str, Any]:
        return {"sent": True}

    def notificar_vecino_descartado(
        self,
        ticket: Ticket,
        motivo: str | None = None,
    ) -> dict[str, Any]:
        self.vecino_descartado_calls.append((ticket.id, motivo))
        return {"sent": True}


def test_mask_phone():
    assert mask_phone("+56912345678") == "+569****5678"
    assert mask_phone("whatsapp:+56912345678") == "whatsapp:+569****5678"
    assert mask_phone("1234") == "****"


def test_format_whatsapp_number():
    assert format_whatsapp_number("+56912345678") == "whatsapp:+56912345678"
    assert format_whatsapp_number("whatsapp:+56912345678") == "whatsapp:+56912345678"


def test_mensajes_vecino_y_cuadrilla_incluyen_links():
    ticket = _load_ticket("ticket_critico.json")

    msg_creado = mensaje_vecino_ticket_creado(ticket, "https://guardared.cl")
    assert "#42" in msg_creado
    assert "Av. Los Aromos 1234, Temuco" in msg_creado
    assert "https://guardared.cl/ticket/42" in msg_creado

    msg_cuadrilla = mensaje_cuadrilla_despacho(ticket, "https://guardared.cl")
    assert "#42" in msg_cuadrilla
    assert build_google_maps_url(ticket.lat, ticket.lng) in msg_cuadrilla
    assert "https://guardared.cl/cuadrilla/42" in msg_cuadrilla

    msg_cierre = mensaje_vecino_cierre(ticket, "https://guardared.cl")
    assert "#42" in msg_cierre
    assert "https://guardared.cl/ticket/42" in msg_cierre

    descartado = _load_ticket("ticket_descartado.json")
    msg_desc = mensaje_vecino_descartado(descartado)
    assert f"#{descartado.id}" in msg_desc


def test_twilio_no_configurado_no_hace_request(monkeypatch: pytest.MonkeyPatch):
    def fail_post(*args, **kwargs):
        raise AssertionError("No debería llamar a Twilio sin credenciales")

    monkeypatch.setattr(httpx, "post", fail_post)
    svc = TwilioWhatsAppService(account_sid="", auth_token="", from_number="")
    res = svc.notificar_vecino_ticket_creado(_load_ticket("ticket_critico.json"))
    assert res == {"sent": False, "reason": "unconfigured"}


def test_twilio_sin_destinatario_no_hace_request(monkeypatch: pytest.MonkeyPatch):
    def fail_post(*args, **kwargs):
        raise AssertionError("No debería llamar a Twilio sin teléfono destino")

    monkeypatch.setattr(httpx, "post", fail_post)
    svc = TwilioWhatsAppService(
        account_sid="AC123",
        auth_token="tok",
        from_number="whatsapp:+14155238886",
        default_cuadrilla_phone="",
    )
    res = svc.notificar_cuadrilla_despacho(_load_ticket("ticket_critico.json"))
    assert res == {"sent": False, "reason": "missing_recipient"}


def test_twilio_envia_mensaje_ok(monkeypatch: pytest.MonkeyPatch):
    captured: dict[str, Any] = {}

    class FakeResponse:
        content = b'{"sid": "SM999"}'

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return {"sid": "SM999"}

    def fake_post(url: str, data: dict[str, str], auth: tuple[str, str], timeout: float):
        captured["url"] = url
        captured["data"] = data
        captured["auth"] = auth
        return FakeResponse()

    monkeypatch.setattr(httpx, "post", fake_post)
    svc = TwilioWhatsAppService(
        account_sid="AC123",
        auth_token="secret",
        from_number="whatsapp:+14155238886",
        default_cuadrilla_phone="+56988887777",
        app_base_url="https://guardared.cl",
    )
    res = svc.notificar_cuadrilla_despacho(_load_ticket("ticket_critico.json"))
    assert res["sent"] is True
    assert res["sid"] == "SM999"
    assert captured["url"] == "https://api.twilio.com/2010-04-01/Accounts/AC123/Messages.json"
    assert captured["auth"] == ("AC123", "secret")
    assert captured["data"]["From"] == "whatsapp:+14155238886"
    assert captured["data"]["To"] == "whatsapp:+56988887777"
    assert "google.com/maps" in captured["data"]["Body"]


def test_twilio_error_http_no_revienta(monkeypatch: pytest.MonkeyPatch):
    def fake_post(*args, **kwargs):
        raise httpx.ConnectError("red caída")

    monkeypatch.setattr(httpx, "post", fake_post)
    svc = TwilioWhatsAppService(
        account_sid="AC123",
        auth_token="secret",
        from_number="whatsapp:+14155238886",
    )
    res = svc.notificar_vecino_cierre(_load_ticket("ticket_critico.json"))
    assert res["sent"] is False
    assert "red caída" in res["reason"]


def test_aceptar_orden_dispara_whatsapp_solo_si_acepta(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "tool_secret", "")
    repo = InMemoryTicketRepo([_load_ticket("ticket_critico.json")])
    wa = FakeWhatsAppNotifier()
    app.dependency_overrides[get_ticket_repo] = lambda: repo
    app.dependency_overrides[get_voice_dispatcher] = lambda: NoOpVoiceDispatcher()
    app.dependency_overrides[get_whatsapp_notifier] = lambda: wa
    try:
        client = TestClient(app)
        assert client.post("/api/tickets/42/aprobar").status_code == 200

        # Si rechaza, no envía WhatsApp
        assert (
            client.post("/api/tickets/42/aceptar-orden", json={"aceptado": False}).status_code
            == 200
        )
        assert wa.cuadrilla_calls == []

        # Si acepta, envía WhatsApp a la cuadrilla
        resp = client.post(
            "/api/tickets/42/aceptar-orden",
            json={"aceptado": True, "empresa_id": 1},
        )
        assert resp.status_code == 200
        assert wa.cuadrilla_calls == [42]
    finally:
        app.dependency_overrides.clear()


def test_mensaje_descartado_usa_motivo_sin_analisis():
    ticket = _load_ticket("ticket_recibido.json")
    msg = mensaje_vecino_descartado(ticket, motivo="Video ilegible, graba con más luz.")
    assert "Video ilegible, graba con más luz." in msg


def test_twilio_advierte_si_app_base_url_es_localhost(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
):
    class FakeResponse:
        content = b'{"sid": "SM1"}'

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return {"sid": "SM1"}

    monkeypatch.setattr(httpx, "post", lambda *a, **k: FakeResponse())
    svc = TwilioWhatsAppService(
        account_sid="AC123",
        auth_token="secret",
        from_number="whatsapp:+14155238886",
        app_base_url="http://localhost:3000",
    )
    with caplog.at_level("WARNING"):
        res = svc.notificar_vecino_ticket_creado(_load_ticket("ticket_critico.json"))
    assert res["sent"] is True
    assert "localhost" in caplog.text
    assert "+56912345678" not in caplog.text


def test_pipeline_procesar_ticket_notifica_vecino_analizado_y_evita_duplicados(
    monkeypatch: pytest.MonkeyPatch,
):
    critico_raw = json.loads((EJEMPLOS_DIR / "ticket_critico.json").read_text(encoding="utf-8"))
    fotos = [Fotograma(segundo=2 * i, nitidez=1.0, jpeg=b"foto%d" % i) for i in range(3)]
    monkeypatch.setattr(pipeline, "mejores_fotogramas", lambda video: fotos)
    monkeypatch.setattr(
        pipeline,
        "analizar_fotogramas",
        lambda f, http=None: Ticket.model_validate(critico_raw).analisis,
    )
    monkeypatch.setattr(
        pipeline,
        "obtener_clima",
        lambda lat, lng, http=None: Ticket.model_validate(critico_raw).clima,
    )

    class _Resp:
        def __init__(self, data):
            self.data = data

    class _SupabaseStub:
        def __init__(self, row):
            self._row = row

        @property
        def storage(self):
            return self

        def from_(self, bucket):
            self._bucket = bucket
            return self

        def upload(self, ruta, datos, opciones):
            return None

        def get_public_url(self, ruta):
            return f"https://x.supabase.co/storage/v1/object/public/{self._bucket}/{ruta}"

        def table(self, nombre):
            return self

        def update(self, campos):
            self._campos = campos
            return self

        def eq(self, col, val):
            return self

        def execute(self):
            if self._row is None:
                return _Resp([])
            return _Resp([{**self._row, **self._campos}])

    wa = FakeWhatsAppNotifier()
    pipeline.procesar_ticket(_SupabaseStub(critico_raw), 42, "v.mp4", -38.7, -72.5, whatsapp=wa)
    assert wa.vecino_creado_calls == [42]

    # Si el UPDATE no afectó filas (otro proceso ya movió el ticket), no notifica de nuevo
    wa2 = FakeWhatsAppNotifier()
    pipeline.procesar_ticket(_SupabaseStub(None), 42, "v.mp4", -38.7, -72.5, whatsapp=wa2)
    assert wa2.vecino_creado_calls == []


def test_pipeline_procesar_ticket_notifica_vecino_descartado_con_motivo(
    monkeypatch: pytest.MonkeyPatch,
):
    recibido_raw = json.loads((EJEMPLOS_DIR / "ticket_recibido.json").read_text(encoding="utf-8"))
    fotos = [Fotograma(segundo=2 * i, nitidez=1.0, jpeg=b"foto%d" % i) for i in range(3)]
    monkeypatch.setattr(pipeline, "mejores_fotogramas", lambda video: fotos)

    def falla(*a, **k):
        raise ErrorVision("salida inválida")

    monkeypatch.setattr(pipeline, "analizar_fotogramas", falla)

    class _Resp:
        def __init__(self, data):
            self.data = data

    class _SupabaseStub:
        def table(self, nombre):
            return self

        def update(self, campos):
            self._campos = campos
            return self

        def eq(self, col, val):
            return self

        def execute(self):
            return _Resp([{**recibido_raw, **self._campos}])

    wa = FakeWhatsAppNotifier()
    res = pipeline.procesar_ticket(_SupabaseStub(), 1, "v.mp4", -38.7, -72.5, whatsapp=wa)
    assert res.estado == "descartado"
    assert len(wa.vecino_descartado_calls) == 1
    tid, motivo = wa.vecino_descartado_calls[0]
    assert tid == recibido_raw["id"]
    assert motivo and "video" in motivo.lower()


def test_meta_envia_oficio_como_documento(monkeypatch: pytest.MonkeyPatch):
    from app.services.whatsapp import MetaWhatsAppService

    captured: dict[str, Any] = {}

    class FakeResponse:
        is_error = False
        content = b'{"messages": [{"id": "wamid.doc1"}]}'

        def json(self) -> dict[str, Any]:
            return {"messages": [{"id": "wamid.doc1"}]}

    def fake_post(url: str, json: dict[str, Any], headers: dict[str, str], timeout: float):
        captured["url"] = url
        captured["json"] = json
        captured["headers"] = headers
        return FakeResponse()

    monkeypatch.setattr(httpx, "post", fake_post)
    ticket = _load_ticket("ticket_critico.json").model_copy(
        update={"estado": "cerrado", "oficio_url": "https://example.supabase.co/storage/v1/object/public/fotos/oficios/42.pdf"}
    )
    svc = MetaWhatsAppService(token="tok", phone_number_id="12345")
    res = svc.notificar_vecino_oficio(ticket)
    assert res["sent"] is True
    assert res["sid"] == "wamid.doc1"
    assert captured["json"]["type"] == "document"
    assert captured["json"]["document"]["link"] == ticket.oficio_url
    assert captured["json"]["document"]["filename"] == "oficio-guardared-42.pdf"


def test_notificar_vecino_oficio_sin_url():
    from app.services.whatsapp import MetaWhatsAppService

    ticket = _load_ticket("ticket_critico.json")
    svc = MetaWhatsAppService(token="tok", phone_number_id="12345")
    assert svc.notificar_vecino_oficio(ticket) == {"sent": False, "reason": "missing_oficio"}


# --- Meta WhatsApp Cloud API (transporte por defecto) ---

def _meta(**kw):
    datos = dict(token="TOKEN", phone_number_id="PNID", graph_version="v25.0",
                 default_cuadrilla_phone="+56987654321", app_base_url="https://guardared.app")
    datos.update(kw)
    return MetaWhatsAppService(**datos)


def test_notifier_por_defecto_es_meta(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "whatsapp_provider", "meta")
    assert isinstance(get_whatsapp_notifier(), MetaWhatsAppService)
    monkeypatch.setattr(settings, "whatsapp_provider", "twilio")
    assert isinstance(get_whatsapp_notifier(), TwilioWhatsAppService)


@respx.mock
def test_meta_envia_texto_libre():
    ruta = respx.post("https://graph.facebook.com/v25.0/PNID/messages").mock(
        return_value=httpx.Response(200, json={"messages": [{"id": "wamid.X"}]}))
    r = _meta().enviar_mensaje("whatsapp:+56912345678", "hola")
    assert r == {"sent": True, "sid": "wamid.X", "response": {"messages": [{"id": "wamid.X"}]}}
    pedido = ruta.calls[0].request
    assert pedido.headers["Authorization"] == "Bearer TOKEN"
    cuerpo = json.loads(pedido.content)
    assert (cuerpo["to"], cuerpo["type"], cuerpo["text"]["body"]) == ("56912345678", "text", "hola")


@respx.mock
def test_meta_rechazo_no_revienta():
    respx.post("https://graph.facebook.com/v25.0/PNID/messages").mock(return_value=httpx.Response(
        400, json={"error": {"code": 131047, "message": "Re-engagement message"}}))
    r = _meta().enviar_mensaje("+56912345678", "hola")
    assert r["sent"] is False and r["reason"] == "HTTP 400" and "131047" in r["response"]


def test_meta_sin_configurar_no_hace_request(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(httpx, "post", lambda *a, **k: pytest.fail("no debe llamar a Meta"))
    assert _meta(token="").enviar_mensaje("+56912345678", "hola") == {"sent": False, "reason": "unconfigured"}
    assert _meta().enviar_mensaje("", "hola")["reason"] == "missing_recipient"


@respx.mock
def test_meta_notifica_cuadrilla_por_defecto():
    ruta = respx.post("https://graph.facebook.com/v25.0/PNID/messages").mock(
        return_value=httpx.Response(200, json={"messages": [{"id": "wamid.Y"}]}))
    _meta().notificar_cuadrilla_despacho(_load_ticket("ticket_critico.json"))
    cuerpo = json.loads(ruta.calls[0].request.content)
    assert cuerpo["to"] == "56987654321" and "Nueva orden despachada" in cuerpo["text"]["body"]


@respx.mock
def test_meta_descarga_media():
    respx.get("https://graph.facebook.com/v25.0/MEDIA1").mock(return_value=httpx.Response(
        200, json={"url": "https://lookaside.fbsbx.com/whatsapp_business/attachments/?mid=1", "mime_type": "video/mp4"}))
    archivo = respx.get("https://lookaside.fbsbx.com/whatsapp_business/attachments/?mid=1").mock(
        return_value=httpx.Response(200, content=b"MP4"))
    assert _meta().descargar_media("MEDIA1") == (b"MP4", "video/mp4")
    assert archivo.calls[0].request.headers["Authorization"] == "Bearer TOKEN"
