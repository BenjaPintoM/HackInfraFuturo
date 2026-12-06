"""Filtro previo de imágenes: calidad local y revisión de contenido (sin red)."""

import json
import shutil
import subprocess

import cv2
import httpx
import numpy as np
import pytest
import respx

from app.contrato import AnalisisVision
from app.ia import pipeline, prefiltro
from app.ia.frames import ErrorCalidad, Fotograma, mejores_fotogramas
from app.ia.prefiltro import (
    RevisionContenido,
    filtrar_por_calidad,
    parsear,
    revisar_calidad,
    revisar_contenido,
)
from app.ia.vision import URL_GEMINI, Proveedor

GEMINI = Proveedor("gemini", URL_GEMINI, "kg", "gemini-3.5-flash-lite", True)
requiere_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg no instalado")


def ruido(lado=320, bajo=40, alto=220):
    return np.random.default_rng(1).integers(bajo, alto, size=(lado, lado, 3), dtype=np.uint8)


def jpeg(img):
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return buf.tobytes()


def respuesta(datos):
    return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(datos)}}]})


# --- Calidad ---------------------------------------------------------------

def test_imagen_con_textura_y_luz_pasa():
    assert revisar_calidad(ruido()) is None
    assert revisar_calidad(jpeg(ruido())) is None


@pytest.mark.parametrize(("imagen", "codigo"), [
    (b"\xff\xd8\xffbasura", "ilegible"),
    (ruido(lado=120), "baja_resolucion"),
    (ruido(bajo=0, alto=30), "oscura"),
    (ruido(bajo=235, alto=256), "sobreexpuesta"),
    (np.full((320, 320, 3), 128, np.uint8), "uniforme"),
    # degradado suave: tiene contraste, pero ningún borde
    (cv2.cvtColor(np.tile(np.linspace(30, 220, 320, dtype=np.uint8), (320, 1)), cv2.COLOR_GRAY2BGR), "borrosa"),
])
def test_detecta_cada_problema_de_calidad(imagen, codigo):
    problema = revisar_calidad(imagen, "foto")
    assert problema is not None and problema.codigo == codigo
    assert problema.mensaje.startswith(("La foto", "No pudimos", "No se ve"))


def test_mensajes_de_video_hablan_del_video():
    assert revisar_calidad(ruido(bajo=0, alto=30), "video").mensaje == "El video está muy oscuro. Grábalo de día o con más luz."


def test_filtra_fotogramas_y_conserva_los_buenos():
    aptas, problema = filtrar_por_calidad([ruido(bajo=0, alto=30), ruido(), ruido(bajo=235, alto=256)])
    assert len(aptas) == 1 and problema is None


def test_sin_fotogramas_buenos_informa_el_problema_mas_frecuente():
    oscura = ruido(bajo=0, alto=30)
    aptas, problema = filtrar_por_calidad([oscura, oscura, ruido(bajo=235, alto=256)])
    assert aptas == [] and problema.codigo == "oscura"


@requiere_ffmpeg
def test_video_negro_se_rechaza_por_calidad(tmp_path):
    ruta = tmp_path / "negro.mp4"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                    "color=c=black:s=640x360:d=5", "-pix_fmt", "yuv420p", str(ruta)], check=True)
    with pytest.raises(ErrorCalidad) as e:
        mejores_fotogramas(ruta)
    assert e.value.codigo == "oscura"


# --- Contenido -------------------------------------------------------------

def test_payload_usa_schema_estricto_y_todas_las_imagenes():
    p = prefiltro.construir_payload([jpeg(ruido()), jpeg(ruido())], "video", "m", imagen_como_objeto=True)
    imagenes = [c for c in p["messages"][1]["content"] if c["type"] == "image_url"]
    assert len(imagenes) == 2 and imagenes[0]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    esquema = p["response_format"]["json_schema"]
    assert esquema["strict"] is True and esquema["schema"]["additionalProperties"] is False


def test_parsear_corrige_apta_incoherente_y_recorta_motivo():
    r = parsear({"choices": [{"message": {"content": json.dumps(
        {"apta": True, "categoria": "contenido_sensible", "motivo": "x" * 500})}}]})
    assert r.apta is False and len(r.motivo) == 200


@respx.mock
@pytest.mark.parametrize(("categoria", "apta"), [("apta", True), ("contenido_sensible", False), ("sin_relacion", False)])
def test_revisar_contenido(categoria, apta):
    respx.post(URL_GEMINI).mock(return_value=respuesta({"apta": apta, "categoria": categoria, "motivo": "ok"}))
    r = revisar_contenido([jpeg(ruido())], "foto", proveedores=[GEMINI])
    assert r.apta is apta and r.categoria == categoria


@respx.mock
def test_si_el_proveedor_falla_no_bloquea():
    respx.post(URL_GEMINI).mock(return_value=httpx.Response(503))
    assert revisar_contenido([jpeg(ruido())], "video", proveedores=[GEMINI]) is None


# --- Integración con el pipeline -------------------------------------------

FOTOS = [Fotograma(segundo=2 * i, nitidez=1.0, jpeg=b"foto%d" % i) for i in range(3)]


def test_pipeline_descarta_contenido_inadecuado_sin_analizarlo(monkeypatch):
    monkeypatch.setattr(prefiltro, "revisar_contenido", lambda *a, **k: RevisionContenido(
        apta=False, categoria="contenido_sensible", motivo="desnudez"))

    def no_llamar(*a, **k):
        raise AssertionError("no debe analizarse")

    monkeypatch.setattr(pipeline, "analizar_fotogramas", no_llamar)
    r = pipeline.analizar_video("x.mp4", 0, 0, fotogramas=FOTOS)
    assert r.estado == "descartado" and r.foto_antes_jpeg is None
    assert r.motivo.startswith("El video contiene material inapropiado")


def test_pipeline_descarta_video_inservible_con_motivo_concreto(monkeypatch):
    def oscuro(video):
        raise ErrorCalidad("oscura", "El video está muy oscuro. Grábalo de día o con más luz.")

    monkeypatch.setattr(pipeline, "mejores_fotogramas", oscuro)
    r = pipeline.analizar_video("x.mp4", 0, 0)
    assert r.estado == "descartado" and r.motivo == "El video está muy oscuro. Grábalo de día o con más luz."


def test_pipeline_sigue_si_el_contenido_es_apto(monkeypatch):
    monkeypatch.setattr(prefiltro, "revisar_contenido", lambda *a, **k: RevisionContenido(
        apta=True, categoria="apta", motivo="árbol y cables"))
    invalida = AnalisisVision(escena_valida=False, contacto="despejado", tipo_linea="desconocida",
                              follaje="ralo", confianza=0, descripcion="Sin cables", fotograma_principal=0)
    monkeypatch.setattr(pipeline, "analizar_fotogramas", lambda f, http=None: invalida)
    r = pipeline.analizar_video("x.mp4", 0, 0, fotogramas=FOTOS)
    assert r.estado == "descartado" and r.motivo == "Sin cables"
