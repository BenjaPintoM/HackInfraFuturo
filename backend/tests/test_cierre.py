"""Tests unitarios para el servicio de verificación y cierre automático (#14)."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx

from app.config import settings
from app.contrato import EstadoTicket, Ticket, VerificacionDespeje
from app.ia.vision import ErrorConfiguracion, ErrorServicioIA, ErrorVision
from app.services import cierre
from app.services.cierre import (
    MAX_FOTO_BYTES,
    UMBRAL_CONFIANZA,
    descargar_foto,
    verificar_y_cerrar,
)
from app.services.supabase_client import ConcurrentStateError, SupabaseAPIError

EJEMPLOS_DIR = Path(__file__).resolve().parents[2] / "contracts" / "ejemplos"


def _ticket_despachado(**overrides: Any) -> Ticket:
    raw = json.loads((EJEMPLOS_DIR / "ticket_critico.json").read_text(encoding="utf-8"))
    raw.update(
        {
            "estado": "despachado",
            "empresa_id": 1,
            "foto_antes_url": "https://example.supabase.co/storage/v1/object/public/fotos/antes/42.jpg",
            "foto_despues_url": "https://example.supabase.co/storage/v1/object/public/fotos/despues/42.jpg?v=999",
        }
    )
    raw.update(overrides)
    return Ticket.model_validate(raw)


class RepoFalso:
    def __init__(self, ticket: Ticket | None) -> None:
        self.tickets: dict[int, Ticket] = {ticket.id: ticket} if ticket is not None else {}
        self.updates: list[tuple[int, dict[str, Any], EstadoTicket | None]] = []
        self.error_get: Exception | None = None
        self.error_update: Exception | None = None

    def get_ticket(self, ticket_id: int) -> Ticket | None:
        if self.error_get is not None:
            raise self.error_get
        return self.tickets.get(ticket_id)

    def update_ticket(
        self,
        ticket_id: int,
        fields: dict[str, Any],
        expected_estado: EstadoTicket | None = None,
    ) -> Ticket:
        self.updates.append((ticket_id, dict(fields), expected_estado))
        if self.error_update is not None:
            raise self.error_update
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
        raise NotImplementedError


class WhatsAppFalso:
    def __init__(self) -> None:
        self.mensajes: list[tuple[str, str]] = []
        self.cierres: list[Ticket] = []

    def enviar_mensaje(self, to_phone: str, body: str) -> dict[str, Any]:
        self.mensajes.append((to_phone, body))
        return {"sent": True, "sid": "wamid.test"}

    def notificar_vecino_ticket_creado(self, ticket: Ticket) -> dict[str, Any]:
        return {"sent": True}

    def notificar_cuadrilla_despacho(
        self,
        ticket: Ticket,
        to_phone: str | None = None,
    ) -> dict[str, Any]:
        return {"sent": True}

    def notificar_vecino_cierre(self, ticket: Ticket) -> dict[str, Any]:
        self.cierres.append(ticket)
        return {"sent": True, "sid": "wamid.cierre"}

    def notificar_vecino_descartado(
        self,
        ticket: Ticket,
        motivo: str | None = None,
    ) -> dict[str, Any]:
        return {"sent": True}


# --- verificar_y_cerrar ----------------------------------------------------


@pytest.fixture(autouse=True)
def oficios(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """Reemplaza la emisión real del oficio (#15): llamaría a Gemini y a Supabase."""
    from app.services import oficio

    emitidos: list[int] = []
    monkeypatch.setattr(
        oficio, "emitir_oficio_en_segundo_plano", lambda ticket_id, *, repo: emitidos.append(ticket_id)
    )
    return emitidos


@pytest.mark.parametrize("confianza", [UMBRAL_CONFIANZA, 0.92])
def test_cierra_ticket_y_notifica_vecino_si_despejado_y_confiable(
    confianza: float,
    caplog: pytest.LogCaptureFixture,
    oficios: list[int],
):
    ticket = _ticket_despachado()
    repo = RepoFalso(ticket)
    wa = WhatsAppFalso()
    descargas: list[str] = []
    recibido_ia: list[tuple[bytes, bytes | None]] = []

    def fake_descargar(url: str) -> bytes:
        descargas.append(url)
        return b"DESPUES" if "despues" in url else b"ANTES"

    esperado = VerificacionDespeje(
        despejado=True,
        confianza=confianza,
        descripcion="Cable despejado sin ramas cercanas.",
    )

    def fake_verificar(despues: bytes, antes: bytes | None) -> VerificacionDespeje:
        recibido_ia.append((despues, antes))
        return esperado

    with caplog.at_level(logging.INFO, logger=cierre.__name__):
        resultado = verificar_y_cerrar(
            42,
            repo=repo,
            whatsapp=wa,
            verificar=fake_verificar,
            descargar=fake_descargar,
        )

    assert resultado == esperado
    assert descargas == [ticket.foto_despues_url, ticket.foto_antes_url]
    assert recibido_ia == [(b"DESPUES", b"ANTES")]
    assert len(repo.updates) == 1
    assert repo.updates[0][0] == 42
    assert repo.updates[0][1]["estado"] == "cerrado"
    assert isinstance(repo.updates[0][1].get("closed_at"), str)
    assert len(repo.updates[0][1]["closed_at"]) >= 20
    assert repo.updates[0][2] == "despachado"
    assert repo.tickets[42].estado == "cerrado"
    assert len(wa.cierres) == 1
    assert wa.cierres[0].estado == "cerrado"
    assert wa.mensajes == []
    assert any("Ticket #42 cerrado (despeje verificado" in r.message for r in caplog.records)
    assert oficios == [42]


def test_falla_del_oficio_no_revierte_el_cierre():
    repo = RepoFalso(_ticket_despachado())
    wa = WhatsAppFalso()

    def emitir_roto(ticket_id: int, *, repo: Any) -> None:
        raise RuntimeError("xhtml2pdf explotó")

    resultado = verificar_y_cerrar(
        42,
        repo=repo,
        whatsapp=wa,
        verificar=lambda d, a: VerificacionDespeje(despejado=True, confianza=0.9, descripcion="Despejado."),
        descargar=lambda url: b"IMG",
        emitir=emitir_roto,
    )

    assert resultado is not None and resultado.despejado
    assert repo.tickets[42].estado == "cerrado"
    assert len(wa.cierres) == 1


def test_no_despejado_mantiene_estado_y_avisa_a_cuadrilla(
    monkeypatch: pytest.MonkeyPatch, oficios: list[int]
):
    monkeypatch.setattr(settings, "cuadrilla_whatsapp_phone", "+56911112222")
    monkeypatch.setattr(settings, "jefe_cuadrilla_phone", "+56933334444")
    repo = RepoFalso(_ticket_despachado())
    wa = WhatsAppFalso()
    esperado = VerificacionDespeje(
        despejado=False,
        confianza=0.88,
        descripcion="Aún queda una rama gruesa tocando el cable superior.",
    )

    resultado = verificar_y_cerrar(
        42,
        repo=repo,
        whatsapp=wa,
        verificar=lambda despues, antes: esperado,
        descargar=lambda url: b"img",
    )

    assert resultado == esperado
    assert repo.updates == [
        (42, {"verificacion": esperado.model_dump(mode="json")}, "despachado")
    ]
    assert repo.tickets[42].estado == "despachado"
    assert wa.cierres == []
    assert len(wa.mensajes) == 1
    telefono, cuerpo = wa.mensajes[0]
    assert telefono == "+56911112222"
    assert "Ticket #42" in cuerpo
    assert "no confirma el despeje" in cuerpo
    assert esperado.descripcion in cuerpo
    assert oficios == []


def test_baja_confianza_no_cierra_y_avisa_a_jefe_como_respaldo(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(settings, "cuadrilla_whatsapp_phone", "")
    monkeypatch.setattr(settings, "jefe_cuadrilla_phone", "+56955556666")
    repo = RepoFalso(_ticket_despachado())
    wa = WhatsAppFalso()
    esperado = VerificacionDespeje(
        despejado=True,
        confianza=0.59,
        descripcion="Foto muy oscura para distinguir el cable.",
    )

    resultado = verificar_y_cerrar(
        42,
        repo=repo,
        whatsapp=wa,
        verificar=lambda despues, antes: esperado,
        descargar=lambda url: b"img",
    )

    assert resultado == esperado
    assert repo.updates == [
        (42, {"verificacion": esperado.model_dump(mode="json")}, "despachado")
    ]
    assert repo.tickets[42].estado == "despachado"
    assert wa.cierres == []
    assert len(wa.mensajes) == 1
    telefono, cuerpo = wa.mensajes[0]
    assert telefono == "+56955556666"
    assert "no se pudo confirmar con claridad" in cuerpo
    assert esperado.descripcion in cuerpo


def test_sin_telefono_cuadrilla_omite_whatsapp_con_warning(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
):
    monkeypatch.setattr(settings, "cuadrilla_whatsapp_phone", "")
    monkeypatch.setattr(settings, "jefe_cuadrilla_phone", "")
    repo = RepoFalso(_ticket_despachado())
    wa = WhatsAppFalso()
    esperado = VerificacionDespeje(
        despejado=False,
        confianza=0.9,
        descripcion="Persisten ramas junto al tendido.",
    )

    with caplog.at_level(logging.WARNING, logger=cierre.__name__):
        resultado = verificar_y_cerrar(
            42,
            repo=repo,
            whatsapp=wa,
            verificar=lambda despues, antes: esperado,
            descargar=lambda url: b"img",
        )

    assert resultado == esperado
    assert wa.mensajes == []
    assert wa.cierres == []
    assert any("no hay teléfono de cuadrilla" in r.message for r in caplog.records)


@pytest.mark.parametrize(
    "error",
    [
        ErrorVision("respuesta inválida"),
        ErrorConfiguracion("falta API key"),
        ErrorServicioIA("proveedor caído"),
        RuntimeError("fallo inesperado"),
    ],
)
def test_error_ia_retorna_none_sin_actualizar_ni_notificar(error: Exception):
    repo = RepoFalso(_ticket_despachado())
    wa = WhatsAppFalso()

    def fake_verificar(despues: bytes, antes: bytes | None) -> VerificacionDespeje:
        raise error

    resultado = verificar_y_cerrar(
        42,
        repo=repo,
        whatsapp=wa,
        verificar=fake_verificar,
        descargar=lambda url: b"img",
    )

    assert resultado is None
    assert repo.updates == []
    assert repo.tickets[42].estado == "despachado"
    assert wa.cierres == []
    assert wa.mensajes == []


def test_fallo_descarga_foto_despues_retorna_none_sin_llamar_ia():
    repo = RepoFalso(_ticket_despachado())
    wa = WhatsAppFalso()
    llamo_ia = False

    def fake_descargar(url: str) -> bytes:
        raise httpx.ConnectError("sin conexión")

    def fake_verificar(despues: bytes, antes: bytes | None) -> VerificacionDespeje:
        nonlocal llamo_ia
        llamo_ia = True
        raise AssertionError("No debería llamarse verificar si falla foto del después")

    resultado = verificar_y_cerrar(
        42,
        repo=repo,
        whatsapp=wa,
        verificar=fake_verificar,
        descargar=fake_descargar,
    )

    assert resultado is None
    assert not llamo_ia
    assert repo.updates == []
    assert wa.cierres == []
    assert wa.mensajes == []


def test_fallo_descarga_foto_antes_continua_con_antes_none(caplog: pytest.LogCaptureFixture):
    repo = RepoFalso(_ticket_despachado())
    wa = WhatsAppFalso()
    argumentos_ia: list[tuple[bytes, bytes | None]] = []

    def fake_descargar(url: str) -> bytes:
        if "antes" in url:
            raise httpx.ReadTimeout("timeout en foto antes")
        return b"FOTO_DESPUES"

    esperado = VerificacionDespeje(
        despejado=True,
        confianza=0.8,
        descripcion="Tendido despejado.",
    )

    def fake_verificar(despues: bytes, antes: bytes | None) -> VerificacionDespeje:
        argumentos_ia.append((despues, antes))
        return esperado

    with caplog.at_level(logging.WARNING, logger=cierre.__name__):
        resultado = verificar_y_cerrar(
            42,
            repo=repo,
            whatsapp=wa,
            verificar=fake_verificar,
            descargar=fake_descargar,
        )

    assert resultado == esperado
    assert argumentos_ia == [(b"FOTO_DESPUES", None)]
    assert repo.tickets[42].estado == "cerrado"
    assert len(wa.cierres) == 1
    assert any("foto del antes" in r.message for r in caplog.records)


@pytest.mark.parametrize(
    "ticket",
    [
        None,
        _ticket_despachado(estado="aprobado"),
        _ticket_despachado(estado="cerrado"),
        _ticket_despachado(foto_despues_url=None),
    ],
)
def test_ticket_no_despachado_o_inexistente_o_sin_foto_omite_verificacion(
    ticket: Ticket | None,
):
    repo = RepoFalso(ticket)
    wa = WhatsAppFalso()
    llamo_ia = False
    llamo_descarga = False

    def fake_descargar(url: str) -> bytes:
        nonlocal llamo_descarga
        llamo_descarga = True
        return b"img"

    def fake_verificar(despues: bytes, antes: bytes | None) -> VerificacionDespeje:
        nonlocal llamo_ia
        llamo_ia = True
        return VerificacionDespeje(despejado=True, confianza=1.0, descripcion="ok")

    resultado = verificar_y_cerrar(
        42,
        repo=repo,
        whatsapp=wa,
        verificar=fake_verificar,
        descargar=fake_descargar,
    )

    assert resultado is None
    assert not llamo_descarga
    assert not llamo_ia
    assert repo.updates == []
    assert wa.cierres == []
    assert wa.mensajes == []


def test_conflicto_concurrente_al_cerrar_no_notifica_al_vecino():
    repo = RepoFalso(_ticket_despachado())
    repo.error_update = ConcurrentStateError("ya fue cerrado por otro proceso")
    wa = WhatsAppFalso()
    esperado = VerificacionDespeje(
        despejado=True,
        confianza=0.95,
        descripcion="Despeje confirmado.",
    )

    resultado = verificar_y_cerrar(
        42,
        repo=repo,
        whatsapp=wa,
        verificar=lambda despues, antes: esperado,
        descargar=lambda url: b"img",
    )

    assert resultado == esperado
    assert len(repo.updates) == 1
    assert repo.updates[0][0] == 42
    assert repo.updates[0][1]["estado"] == "cerrado"
    assert isinstance(repo.updates[0][1].get("closed_at"), str)
    assert len(repo.updates[0][1]["closed_at"]) >= 20
    assert repo.updates[0][2] == "despachado"
    assert wa.cierres == []
    assert wa.mensajes == []


def test_error_supabase_en_get_o_update_nunca_propaga():
    repo_get = RepoFalso(_ticket_despachado())
    repo_get.error_get = SupabaseAPIError("502")
    wa = WhatsAppFalso()
    assert (
        verificar_y_cerrar(
            42,
            repo=repo_get,
            whatsapp=wa,
            verificar=lambda d, a: VerificacionDespeje(despejado=True, confianza=1.0, descripcion="ok"),
            descargar=lambda url: b"img",
        )
        is None
    )

    repo_upd = RepoFalso(_ticket_despachado())
    repo_upd.error_update = SupabaseAPIError("502")
    assert (
        verificar_y_cerrar(
            42,
            repo=repo_upd,
            whatsapp=wa,
            verificar=lambda d, a: VerificacionDespeje(despejado=True, confianza=1.0, descripcion="ok"),
            descargar=lambda url: b"img",
        )
        is None
    )
    assert wa.cierres == []


# --- descargar_foto --------------------------------------------------------


@respx.mock
def test_descargar_foto_ok_conserva_query_y_sigue_redirecciones():
    url_origen = "https://example.supabase.co/storage/v1/object/public/fotos/despues/42.jpg?v=1700000"
    url_final = "https://cdn.example.supabase.co/fotos/despues/42.jpg?v=1700000"
    ruta_origen = respx.get(url_origen).mock(
        return_value=httpx.Response(302, headers={"Location": url_final})
    )
    ruta_final = respx.get(url_final).mock(
        return_value=httpx.Response(200, content=b"\xff\xd8\xff\xe0foto-ok")
    )

    datos = descargar_foto(url_origen)

    assert datos == b"\xff\xd8\xff\xe0foto-ok"
    assert ruta_origen.call_count == 1
    assert str(ruta_origen.calls[0].request.url) == url_origen
    assert ruta_final.call_count == 1


@respx.mock
def test_descargar_foto_404_lanza_http_status_error():
    url = "https://example.supabase.co/storage/v1/object/public/fotos/despues/404.jpg"
    respx.get(url).mock(return_value=httpx.Response(404))

    with pytest.raises(httpx.HTTPStatusError):
        descargar_foto(url)


@respx.mock
def test_descargar_foto_supera_max_bytes_lanza_value_error():
    url = "https://example.supabase.co/storage/v1/object/public/fotos/despues/enorme.jpg"
    cuerpo_enorme = b"x" * (MAX_FOTO_BYTES + 1)
    respx.get(url).mock(return_value=httpx.Response(200, content=cuerpo_enorme))

    with pytest.raises(ValueError, match="límite"):
        descargar_foto(url)


@respx.mock
def test_descargar_foto_supera_max_bytes_en_stream_sin_content_length():
    url = "https://example.supabase.co/storage/v1/object/public/fotos/despues/stream.jpg"

    class StreamGrande(httpx.SyncByteStream):
        def __iter__(self):
            bloque = b"a" * (1024 * 1024)
            for _ in range(11):
                yield bloque

    respx.get(url).mock(return_value=httpx.Response(200, stream=StreamGrande()))

    with pytest.raises(ValueError, match="límite"):
        descargar_foto(url)
