"""Emisión del oficio (#15): orquestación con repo, IA y PDF falsos (sin red)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx

from app.config import settings
from app.contrato import EstadoTicket, Ticket
from app.services.oficio import (
    ErrorOficio,
    OficioNoEmitible,
    emitir_oficio,
    emitir_oficio_en_segundo_plano,
)
from app.services.oficio_pdf import DatosOficio
from app.services.supabase_client import SupabaseAPIError, SupabaseTicketRepository

EJEMPLOS = Path(__file__).resolve().parents[2] / "contracts" / "ejemplos"
ANTES = "https://x.supabase.co/storage/v1/object/public/fotos/antes/42.jpg"
DESPUES = "https://x.supabase.co/storage/v1/object/public/fotos/despues/42.jpg?v=9"
AHORA = datetime(2026, 12, 6, 15, 0, tzinfo=UTC)


def _ticket(estado: EstadoTicket = "cerrado", **cambios: Any) -> Ticket:
    raw = json.loads((EJEMPLOS / "ticket_critico.json").read_text(encoding="utf-8"))
    raw.update({"estado": estado, "empresa_id": 1, "foto_antes_url": ANTES, "foto_despues_url": DESPUES}, **cambios)
    return Ticket.model_validate(raw)


class Repo:
    def __init__(self, ticket: Ticket | None) -> None:
        self.ticket = ticket
        self.subidas: list[tuple[int, bytes]] = []
        self.updates: list[dict[str, Any]] = []
        self.error_subida: Exception | None = None

    def get_ticket(self, ticket_id: int) -> Ticket | None:
        return self.ticket

    def update_ticket(self, ticket_id: int, fields: dict[str, Any], expected_estado: EstadoTicket | None = None) -> Ticket:
        assert expected_estado is None
        self.updates.append(fields)
        assert self.ticket is not None
        self.ticket = self.ticket.model_copy(update=fields)
        return self.ticket

    def upload_foto_despues(self, *a: Any) -> str:
        raise NotImplementedError

    def upload_oficio(self, ticket_id: int, pdf: bytes) -> str:
        if self.error_subida:
            raise self.error_subida
        self.subidas.append((ticket_id, pdf))
        return f"https://x.supabase.co/storage/v1/object/public/fotos/oficios/{ticket_id}.pdf?v=1"


class Generador:
    def __init__(self) -> None:
        self.datos: list[DatosOficio] = []

    def __call__(self, datos: DatosOficio) -> bytes:
        self.datos.append(datos)
        return b"%PDF-1.4 falso"


def _descargar(url: str) -> bytes:
    return b"FOTO-DESPUES" if "despues" in url else b"FOTO-ANTES"


def test_emite_sube_y_guarda_url(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "oficio_municipalidad", "Ilustre Municipalidad de Prueba")
    monkeypatch.setattr(settings, "app_base_url", "https://guardared.test")
    repo, gen = Repo(_ticket()), Generador()

    t = emitir_oficio(42, repo=repo, redactar=lambda t: "Resumen IA.", descargar=_descargar, generar=gen, ahora=AHORA)

    assert t.oficio_url and t.oficio_url.endswith("/oficios/42.pdf?v=1")
    assert repo.subidas == [(42, b"%PDF-1.4 falso")]
    assert repo.updates == [{"oficio_url": t.oficio_url}]
    d = gen.datos[0]
    assert (d.resumen, d.municipalidad, d.emitido_en) == ("Resumen IA.", "Ilustre Municipalidad de Prueba", AHORA)
    assert (d.foto_antes, d.foto_despues) == (b"FOTO-ANTES", b"FOTO-DESPUES")
    assert d.url_seguimiento == "https://guardared.test/ticket/42"


def test_si_la_ia_falla_usa_resumen_de_respaldo():
    gen = Generador()

    def ia_caida(t: Ticket) -> str:
        raise RuntimeError("Gemini 503")

    emitir_oficio(42, repo=Repo(_ticket()), redactar=ia_caida, descargar=_descargar, generar=gen)
    assert "Ticket #42" in gen.datos[0].resumen


def test_foto_que_no_descarga_sale_como_none():
    gen = Generador()

    def descargar(url: str) -> bytes:
        if "antes" in url:
            raise httpx.ConnectError("sin red")
        return b"D"

    emitir_oficio(42, repo=Repo(_ticket()), redactar=lambda t: "R.", descargar=descargar, generar=gen)
    assert (gen.datos[0].foto_antes, gen.datos[0].foto_despues) == (None, b"D")


def test_sin_fotos_no_intenta_descargar():
    gen = Generador()

    def no_llamar(url: str) -> bytes:
        raise AssertionError("no debía descargar")

    emitir_oficio(42, repo=Repo(_ticket(foto_antes_url=None, foto_despues_url=None)), redactar=lambda t: "R.", descargar=no_llamar, generar=gen)
    assert gen.datos[0].foto_antes is None


@pytest.mark.parametrize("ticket", [None, _ticket("despachado"), _ticket("descartado")])
def test_no_emitible_si_no_existe_o_no_esta_cerrado(ticket: Ticket | None):
    def no_llamar(*a: Any) -> Any:
        raise AssertionError("no debía llegar aquí")

    with pytest.raises(OficioNoEmitible):
        emitir_oficio(42, repo=Repo(ticket), redactar=no_llamar, descargar=no_llamar, generar=no_llamar)


def test_error_al_generar_pdf():
    def roto(d: DatosOficio) -> bytes:
        raise ValueError("plantilla rota")

    repo = Repo(_ticket())
    with pytest.raises(ErrorOficio, match="PDF"):
        emitir_oficio(42, repo=repo, redactar=lambda t: "R.", descargar=_descargar, generar=roto)
    assert repo.updates == []


def test_error_al_subir_no_guarda_url():
    repo = Repo(_ticket())
    repo.error_subida = SupabaseAPIError("403")
    with pytest.raises(ErrorOficio, match="guardar"):
        emitir_oficio(42, repo=repo, redactar=lambda t: "R.", descargar=_descargar, generar=Generador())
    assert repo.updates == []


def test_en_segundo_plano_nunca_lanza(monkeypatch: pytest.MonkeyPatch):
    assert emitir_oficio_en_segundo_plano(42, repo=Repo(_ticket("despachado"))) is None


@respx.mock
def test_repo_supabase_sube_oficio_como_pdf():
    ruta = respx.post("https://x.supabase.co/storage/v1/object/fotos/oficios/42.pdf").mock(
        return_value=httpx.Response(200, json={"Key": "fotos/oficios/42.pdf"})
    )
    repo = SupabaseTicketRepository(base_url="https://x.supabase.co", service_role_key="srk", bucket="fotos")

    url = repo.upload_oficio(42, b"%PDF-1.4")

    req = ruta.calls.last.request
    assert req.headers["content-type"] == "application/pdf"
    assert req.headers["x-upsert"] == "true"
    assert req.content == b"%PDF-1.4"
    assert url.startswith("https://x.supabase.co/storage/v1/object/public/fotos/oficios/42.pdf?v=")


@respx.mock
def test_repo_supabase_error_de_subida():
    respx.post("https://x.supabase.co/storage/v1/object/fotos/oficios/42.pdf").mock(return_value=httpx.Response(400))
    repo = SupabaseTicketRepository(base_url="https://x.supabase.co", service_role_key="srk")
    with pytest.raises(SupabaseAPIError, match="oficio"):
        repo.upload_oficio(42, b"%PDF")
