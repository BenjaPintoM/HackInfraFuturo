import shutil
import subprocess

import cv2
import numpy as np
import pytest

from app.ia.frames import ErrorFotogramas, extraer_fotogramas, mejores_fotogramas, nitidez, seleccionar_nitidos

requiere_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg no instalado")


def tablero(n=8, lado=320):
    celda = lado // n
    img = np.indices((lado, lado)).sum(axis=0) // celda % 2 * 255
    return cv2.cvtColor(img.astype(np.uint8), cv2.COLOR_GRAY2BGR)


@pytest.fixture
def video(tmp_path):
    """Video sintético de 9 s y 1920 px de ancho."""
    ruta = tmp_path / "video.mp4"
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
         "testsrc2=size=1920x1080:rate=10:duration=9", "-pix_fmt", "yuv420p", str(ruta)],
        check=True,
    )
    return ruta


def test_nitidez_distingue_borroso():
    nitida = tablero()
    borrosa = cv2.GaussianBlur(nitida, (31, 31), 0)
    assert nitidez(nitida) > 10 * nitidez(borrosa)


def test_selecciona_los_mas_nitidos_en_orden_temporal():
    base = tablero()
    imagenes = [
        cv2.GaussianBlur(base, (41, 41), 0),  # 0 muy borrosa
        base,                                 # 1 nítida
        cv2.GaussianBlur(base, (21, 21), 0),  # 2 borrosa
        base,                                 # 3 nítida
        cv2.GaussianBlur(base, (5, 5), 0),    # 4 casi nítida
    ]
    elegidos = seleccionar_nitidos(imagenes, n=3)
    assert [f.segundo for f in elegidos] == [2, 6, 8]  # índices 1, 3, 4 × 2 s
    assert all(f.jpeg.startswith(b"\xff\xd8") for f in elegidos)


def test_menos_fotogramas_que_n():
    assert len(seleccionar_nitidos([tablero()], n=3)) == 1


@requiere_ffmpeg
def test_extrae_uno_cada_2_segundos_y_reduce_ancho(video):
    imagenes = extraer_fotogramas(video)
    assert len(imagenes) in (4, 5)  # 9 s / 2 s, según cómo redondee FFmpeg el último
    assert imagenes[0].shape[1] == 1280


@requiere_ffmpeg
def test_mejores_fotogramas_devuelve_3(video):
    assert len(mejores_fotogramas(video)) == 3


def test_video_inexistente(tmp_path):
    with pytest.raises(ErrorFotogramas):
        extraer_fotogramas(tmp_path / "no.mp4")


@requiere_ffmpeg
def test_archivo_corrupto(tmp_path):
    malo = tmp_path / "malo.mp4"
    malo.write_bytes(b"esto no es un video")
    with pytest.raises(ErrorFotogramas):
        extraer_fotogramas(malo)
