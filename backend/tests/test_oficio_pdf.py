"""Tests unitarios para el renderizado del oficio PDF de respaldo legal (#15)."""

from __future__ import annotations

import base64
import json
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from app.contrato import Ticket
from app.ia.riesgo import DESCRIPCION_CONTACTO, ETIQUETAS_NIVEL
from app.services import oficio_pdf
from app.services.oficio_pdf import (
    DatosOficio,
    ErrorPDF,
    formatear_fecha_es,
    foto_data_uri,
    generar_pdf,
    html_a_pdf,
    numero_oficio,
    renderizar_html,
)

_EJEMPLO_TICKET = (
    Path(__file__).resolve().parents[2] / "contracts" / "ejemplos" / "ticket_critico.json"
)
_MUNI = "Ilustre Municipalidad de Las Condes"
_EMITIDO = datetime(2026, 12, 6, 15, 30, tzinfo=timezone.utc)  # 12:30 en Chile


def _imagen_bytes(
    ancho: int,
    alto: int,
    *,
    formato: str = "PNG",
    modo: str = "RGB",
    color: tuple[int, ...] = (40, 110, 70),
    exif: bytes | None = None,
) -> bytes:
    """Genera una imagen en memoria con Pillow para pruebas 100% offline."""
    img = Image.new(modo, (ancho, alto), color)
    buf = BytesIO()
    kwargs = {"exif": exif} if exif is not None else {}
    img.save(buf, format=formato, **kwargs)
    return buf.getvalue()


@pytest.fixture
def ticket_cerrado() -> Ticket:
    """Ticket completo basado en el ejemplo oficial, cerrado y con foto de respaldo."""
    crudo = json.loads(_EJEMPLO_TICKET.read_text(encoding="utf-8"))
    base = Ticket.model_validate(crudo)
    return base.model_copy(
        update={
            "estado": "cerrado",
            "empresa_id": 7,
            "foto_despues_url": "https://example.supabase.co/storage/v1/object/public/fotos/despues/42.jpg",
        }
    )


# --- Folio y fechas en hora de Chile ---


def test_numero_oficio_formato_y_anio_en_hora_chile():
    # 2026-01-01 02:00 UTC corresponde al 31-12-2025 23:00 en America/Santiago (UTC-3).
    assert numero_oficio(42, datetime(2026, 1, 1, 2, 0, tzinfo=timezone.utc)) == "GR-2025-00042"
    # 2026-01-01 03:00 UTC corresponde al 01-01-2026 00:00 en America/Santiago.
    assert numero_oficio(42, datetime(2026, 1, 1, 3, 0, tzinfo=timezone.utc)) == "GR-2026-00042"
    assert numero_oficio(7, _EMITIDO) == "GR-2026-00007"


@pytest.mark.parametrize(
    "fecha_utc,esperado",
    [
        (datetime(2026, 12, 6, 15, 0, tzinfo=timezone.utc), "6 de diciembre de 2026"),
        (datetime(2026, 1, 1, 2, 0, tzinfo=timezone.utc), "31 de diciembre de 2025"),
        (datetime(2026, 5, 21, 16, 0, tzinfo=timezone.utc), "21 de mayo de 2026"),
        (datetime(2026, 9, 18, 12, 0, tzinfo=timezone.utc), "18 de septiembre de 2026"),
    ],
)
def test_fecha_en_espanol_sin_depender_de_locale(fecha_utc, esperado):
    assert formatear_fecha_es(fecha_utc) == esperado


# --- Procesamiento de fotografías (foto_data_uri) ---


@pytest.mark.parametrize(
    "formato,modo,color",
    [
        ("PNG", "RGBA", (20, 90, 160, 180)),
        ("WEBP", "RGB", (180, 120, 40)),
    ],
)
def test_foto_data_uri_convierte_png_y_webp_a_jpeg(formato, modo, color):
    cruda = _imagen_bytes(200, 120, formato=formato, modo=modo, color=color)
    uri = foto_data_uri(cruda)

    assert uri is not None
    assert uri.startswith("data:image/jpeg;base64,")
    decodificada = base64.b64decode(uri.split(",", 1)[1])
    with Image.open(BytesIO(decodificada)) as img:
        assert img.format == "JPEG"
        assert img.mode == "RGB"
        assert img.size == (200, 120)


def test_foto_data_uri_reduce_imagen_3000x1000_a_lado_max_1000():
    grande = _imagen_bytes(3000, 1000, formato="JPEG")
    uri = foto_data_uri(grande, lado_max=1000)

    assert uri is not None
    decodificada = base64.b64decode(uri.split(",", 1)[1])
    with Image.open(BytesIO(decodificada)) as img:
        assert max(img.size) == 1000
        assert img.size == (1000, 333)


def test_foto_data_uri_respeta_orientacion_exif():
    # Imagen 200x100 con EXIF Orientation=6 (rotada 90° horario -> queda 100x200).
    exif = Image.Exif()
    exif[274] = 6
    rotada = _imagen_bytes(200, 100, formato="JPEG", exif=exif.tobytes())
    uri = foto_data_uri(rotada)

    assert uri is not None
    decodificada = base64.b64decode(uri.split(",", 1)[1])
    with Image.open(BytesIO(decodificada)) as img:
        assert img.size == (100, 200)


@pytest.mark.parametrize("entrada", [None, b"", b"no-es-una-imagen-valida-123456"])
def test_foto_data_uri_invalida_o_vacia_devuelve_none(entrada):
    assert foto_data_uri(entrada) is None


# --- Renderizado HTML ---


def test_renderizar_html_completo_y_privacidad(ticket_cerrado):
    resumen = (
        "Se verificó la proximidad de la rama al tendido de media tensión.\n"
        "La cuadrilla ejecutó la poda preventiva sin incidentes."
    )
    datos = DatosOficio(
        ticket=ticket_cerrado,
        resumen=resumen,
        emitido_en=_EMITIDO,
        municipalidad=_MUNI,
        foto_antes=_imagen_bytes(160, 120, formato="JPEG"),
        foto_despues=None,
        url_seguimiento="https://guardared.cl/seguimiento/42",
    )

    html = renderizar_html(datos)

    # Encabezado y antecedentes
    assert _MUNI in html
    assert "Dirección de Aseo y Ornato" in html
    assert "OFICIO N° GR-2026-00042" in html
    assert "6 de diciembre de 2026" in html
    assert "Ticket #42" in html
    assert "Av. Los Aromos 1234, Temuco" in html
    assert "-38.73590, -72.59040" in html
    assert "https://www.openstreetmap.org/?mlat=-38.73590&amp;mlon=-72.59040#map=18/-38.73590/-72.59040" in html
    assert "WhatsApp (reporte ciudadano)" in html

    # Evaluación técnica, riesgo y clima
    assert DESCRIPCION_CONTACTO["contacto"] in html
    assert "Media tensión" in html
    assert "86%" in html
    assert "Rama de aromo apoyada sobre línea de media tensión" in html
    assert ETIQUETAS_NIVEL["critico"] in html
    assert "1.73" in html
    assert "Empresa eléctrica" in html
    assert "68.4 km/h" in html
    assert "22.1 mm" in html
    assert "72 h" in html
    assert "Open-Meteo" in html

    # Intervención, fotos, resumen y pie
    assert "CERRADO" in html
    assert "Empresa N° 7" in html
    assert "data:image/jpeg;base64," in html
    assert "Fotografía no disponible" in html
    assert "Se verificó la proximidad de la rama al tendido de media tensión.<br>La cuadrilla ejecutó la poda preventiva sin incidentes." in html
    assert "https://guardared.cl/seguimiento/42" in html

    # Privacidad: nunca incluir reporter_phone ni sus dígitos finales
    assert ticket_cerrado.reporter_phone not in html
    assert ticket_cerrado.reporter_phone.lstrip("+") not in html
    assert ticket_cerrado.reporter_phone[-4:] not in html


def test_renderizar_html_escapa_html_en_resumen(ticket_cerrado):
    datos = DatosOficio(
        ticket=ticket_cerrado,
        resumen='Alerta <script>alert("xss")</script>\nSegunda línea & <b>fin</b>',
        emitido_en=_EMITIDO,
        municipalidad=_MUNI,
    )

    html = renderizar_html(datos)

    assert "<script>" not in html
    assert "&lt;script&gt;alert(&#34;xss&#34;)&lt;/script&gt;<br>Segunda línea &amp; &lt;b&gt;fin&lt;/b&gt;" in html


def test_renderizar_html_tolera_campos_opcionales_en_none(ticket_cerrado):
    ticket_minimo = ticket_cerrado.model_copy(
        update={
            "estado": "despachado",
            "direccion": None,
            "riesgo": None,
            "riesgo_detalle": None,
            "jurisdiccion": None,
            "analisis": None,
            "clima": None,
            "empresa_id": None,
            "foto_antes_url": None,
            "foto_despues_url": None,
        }
    )
    datos = DatosOficio(
        ticket=ticket_minimo,
        resumen="Resumen de respaldo mínimo.",
        emitido_en=_EMITIDO,
        municipalidad=_MUNI,
    )

    html = renderizar_html(datos)

    assert "Sin dirección registrada" in html
    assert "No disponible" in html
    assert "No asignada" in html
    assert "Pendiente" in html
    assert html.count("Fotografía no disponible") == 2
    assert ticket_minimo.reporter_phone not in html


# --- Generación de PDF y manejo de errores ---


def test_generar_pdf_valido_con_dos_fotos_y_peso_acotado(ticket_cerrado):
    datos = DatosOficio(
        ticket=ticket_cerrado,
        resumen="Poda preventiva completada y verificada visualmente.",
        emitido_en=_EMITIDO,
        municipalidad=_MUNI,
        foto_antes=_imagen_bytes(1600, 1200, formato="JPEG", color=(140, 90, 50)),
        foto_despues=_imagen_bytes(1600, 1200, formato="PNG", color=(60, 150, 80)),
        url_seguimiento="https://guardared.cl/seguimiento/42",
    )

    pdf = generar_pdf(datos)

    assert pdf.startswith(b"%PDF")
    assert len(pdf) < 2 * 1024 * 1024


def test_html_a_pdf_lanza_error_si_pisa_reporta_err(monkeypatch):
    def create_pdf_fallido(html, dest, encoding="utf-8"):
        return SimpleNamespace(err=1)

    monkeypatch.setattr(oficio_pdf.pisa, "CreatePDF", create_pdf_fallido)

    with pytest.raises(ErrorPDF):
        html_a_pdf("<html><body>Prueba</body></html>")


def test_html_a_pdf_lanza_error_si_salida_no_es_pdf(monkeypatch):
    def create_pdf_corrupto(html, dest, encoding="utf-8"):
        dest.write(b"NO-ES-UN-PDF")
        return SimpleNamespace(err=0)

    monkeypatch.setattr(oficio_pdf.pisa, "CreatePDF", create_pdf_corrupto)

    with pytest.raises(ErrorPDF):
        html_a_pdf("<html><body>Prueba</body></html>")
