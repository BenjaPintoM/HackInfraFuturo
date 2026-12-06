"""Unión de video + ubicación por WhatsApp (#6) con repositorio en memoria."""

from __future__ import annotations

import threading
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
import pytest
import respx

from app.contrato import Ticket
from app.services import ingesta_whatsapp as ing
from app.services.ingesta_whatsapp import Ingesta, Lugar, MensajeEntrante, parece_direccion
from app.services.reportes import Pendiente, SupabaseReportesRepo

TEL = "+56912345678"
AHORA = datetime.now(timezone.utc)


class RepoMemoria:
    def __init__(self) -> None:
        self.filas: dict[str, Pendiente] = {}
        self.tickets: list[dict[str, Any]] = []

    def obtener(self, phone):
        return self.filas.get(phone)

    def guardar(self, phone, campos):
        actual = self.filas.get(phone) or Pendiente(phone=phone, expires_at=AHORA + timedelta(minutes=10))
        self.filas[phone] = replace(actual, **campos)
        return self.filas[phone]

    def borrar(self, phone):
        self.filas.pop(phone, None)

    def crear_ticket(self, campos):
        self.tickets.append(campos)
        return Ticket.model_validate({
            **campos, "id": len(self.tickets), "riesgo": None, "riesgo_detalle": None, "jurisdiccion": None,
            "analisis": None, "clima": None, "empresa_id": None, "foto_antes_url": None,
            "foto_despues_url": None, "oficio_url": None, "created_at": AHORA, "updated_at": AHORA,
        })


@pytest.fixture
def entorno():
    repo, respuestas, analizados = RepoMemoria(), [], []
    ingesta = Ingesta(
        repo,
        lambda tel, msg: respuestas.append(msg),
        geo_inversa=lambda lat, lng: Lugar(lat, lng, "Av. Los Aromos 1234, Temuco", "Temuco"),
        geo_buscar=lambda texto: Lugar(-38.74, -72.59, "Los Aromos 1234, Temuco", "Temuco") if "Aromos" in texto else None,
        analizar=lambda ticket, media_id: analizados.append((ticket.id, media_id)),
        comuna_id=1,
    )
    return ingesta, repo, respuestas, analizados


def video(mid="MEDIA1"):
    return MensajeEntrante(id="w1", telefono=TEL, tipo="video", media_id=mid, media_tipo="video/mp4")


def ubicacion():
    return MensajeEntrante(id="w2", telefono=TEL, tipo="location", lat=-38.7359, lng=-72.5904)


def texto(t):
    return MensajeEntrante(id="w3", telefono=TEL, tipo="text", texto=t)


def test_video_y_luego_ubicacion_crea_ticket(entorno):
    ingesta, repo, respuestas, analizados = entorno
    ingesta.manejar(video())
    assert "Video recibido" in respuestas[-1] and "ubicación" in respuestas[-1]
    assert repo.tickets == []

    ingesta.manejar(ubicacion())
    assert repo.tickets == [{"reporter_phone": TEL, "lat": -38.7359, "lng": -72.5904,
                             "direccion": "Av. Los Aromos 1234, Temuco", "comuna_id": 1, "estado": "recibido"}]
    assert "Av. Los Aromos 1234, Temuco" in respuestas[-1] and "Ticket #1" in respuestas[-1]
    assert TEL not in repo.filas  # se limpia el pendiente del vecino
    assert repo.filas["ticket:1"].video_url == "wa-media:MEDIA1"  # referencia guardada (#59)
    assert analizados == [(1, "MEDIA1")]


def test_ubicacion_y_luego_video_crea_ticket(entorno):
    ingesta, repo, respuestas, analizados = entorno
    ingesta.manejar(ubicacion())
    assert "📍 Recibido: Av. Los Aromos 1234, Temuco" in respuestas[-1] and "video" in respuestas[-1]
    ingesta.manejar(video("M2"))
    assert len(repo.tickets) == 1 and analizados == [(1, "M2")]


def test_direccion_escrita_como_respaldo(entorno):
    ingesta, repo, respuestas, analizados = entorno
    ingesta.manejar(video())
    ingesta.manejar(texto("Los Aromos 1234, Temuco"))
    assert repo.tickets[0]["lat"] == -38.74 and repo.tickets[0]["direccion"] == "Los Aromos 1234, Temuco"
    assert analizados == [(1, "MEDIA1")]


def test_direccion_no_encontrada_pide_ubicacion(entorno):
    ingesta, repo, respuestas, _ = entorno
    ingesta.manejar(video())
    ingesta.manejar(texto("Calle Inventada 999"))
    assert "No encontré esa dirección" in respuestas[-1]
    assert repo.tickets == [] and repo.filas[TEL].tiene_video  # el video sigue guardado


def test_saludo_da_instrucciones_sin_tocar_la_base(entorno):
    ingesta, repo, respuestas, _ = entorno
    ingesta.manejar(texto("hola"))
    assert respuestas[-1].startswith("Hola 👋") and repo.filas == {}


def test_texto_con_reporte_a_medias_recuerda_lo_que_falta(entorno):
    ingesta, repo, respuestas, _ = entorno
    ingesta.manejar(ubicacion())
    ingesta.manejar(texto("ok"))
    assert "video" in respuestas[-1]


def test_foto_pide_video(entorno):
    ingesta, repo, respuestas, _ = entorno
    ingesta.manejar(MensajeEntrante(id="w9", telefono=TEL, tipo="image", media_id="IMG"))
    assert "video" in respuestas[-1] and repo.filas == {}


def test_reporte_vencido_empieza_de_nuevo(entorno):
    ingesta, repo, respuestas, analizados = entorno
    repo.filas[TEL] = Pendiente(phone=TEL, video_url="wa-media:VIEJO", expires_at=AHORA - timedelta(seconds=1))
    ingesta.manejar(ubicacion())
    assert respuestas[-1].startswith("⌛") and repo.tickets == []  # el video viejo no cuenta
    assert repo.filas[TEL].video_url is None and repo.filas[TEL].tiene_ubicacion


def test_error_de_base_avisa_al_vecino(entorno):
    ingesta, repo, respuestas, _ = entorno

    def falla(phone):
        raise RuntimeError("Supabase caído")

    repo.obtener = falla
    ingesta.manejar(video())
    assert respuestas == [ing.MSG_ERROR]


def test_mensajes_simultaneos_se_unen(entorno):
    """Video y ubicación llegan a la vez en hilos distintos: se crea exactamente un ticket."""
    ingesta, repo, _, analizados = entorno
    original = repo.obtener

    def lento(phone):
        r = original(phone)
        threading.Event().wait(0.05)  # ensancha la ventana de carrera
        return r

    repo.obtener = lento
    hilos = [threading.Thread(target=ingesta.manejar, args=(m,)) for m in (video(), ubicacion())]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert len(repo.tickets) == 1 and len(analizados) == 1


@pytest.mark.parametrize("t,esperado", [
    ("Los Aromos 1234, Temuco", True), ("Los Aromos con Pedro de Valdivia", True),
    ("hola", False), ("ok", False), ("gracias!", False),
])
def test_parece_direccion(t, esperado):
    assert parece_direccion(t) is esperado


def test_analisis_fallido_avisa_y_no_lanza(monkeypatch):
    enviados = []

    class WaFalso:
        def descargar_media(self, media_id):
            raise httpx.HTTPStatusError("expirado", request=None, response=None)  # type: ignore[arg-type]

        def enviar_mensaje(self, tel, msg):
            enviados.append((tel, msg))

    monkeypatch.setattr("app.services.whatsapp.MetaWhatsAppService", WaFalso)
    ticket = RepoMemoria().crear_ticket({"reporter_phone": TEL, "lat": -38.7, "lng": -72.6, "direccion": None,
                                         "comuna_id": 1, "estado": "recibido"})
    ing.analizar_ticket(ticket, "MEDIA1")
    assert enviados and "Ticket #1" in enviados[0][1]


# --- SupabaseReportesRepo (PostgREST) ---

URL = "https://x.supabase.co/rest/v1"


@respx.mock
def test_repo_supabase_upsert_y_lectura():
    repo = SupabaseReportesRepo("https://x.supabase.co", "KEY")
    vence = (AHORA + timedelta(minutes=10)).isoformat()
    ruta = respx.post(f"{URL}/reportes_pendientes").mock(return_value=httpx.Response(
        201, json=[{"phone": TEL, "video_url": "wa-media:M", "lat": None, "lng": None, "direccion": None, "expires_at": vence}]))
    p = repo.guardar(TEL, {"video_url": "wa-media:M"})
    pedido = ruta.calls[0].request
    assert pedido.url.params["on_conflict"] == "phone"
    assert "merge-duplicates" in pedido.headers["Prefer"] and pedido.headers["apikey"] == "KEY"
    assert p.tiene_video and not p.tiene_ubicacion and not p.vencido()

    respx.get(f"{URL}/reportes_pendientes").mock(return_value=httpx.Response(200, json=[]))
    assert repo.obtener(TEL) is None


@respx.mock
def test_repo_supabase_error_se_traduce():
    from app.services.supabase_client import SupabaseAPIError

    respx.delete(f"{URL}/reportes_pendientes").mock(return_value=httpx.Response(401, text="bad key"))
    with pytest.raises(SupabaseAPIError, match="bad key"):
        SupabaseReportesRepo("https://x.supabase.co", "KEY").borrar(TEL)
