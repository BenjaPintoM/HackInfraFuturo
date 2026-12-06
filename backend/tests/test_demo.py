"""Pruebas unitarias del módulo de caché para el modo demo (app.ia.demo)."""

from __future__ import annotations

import logging
import os
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from pydantic import BaseModel, ConfigDict

from app.config import settings
from app.contrato import Clima
from app.ia.demo import (
    clave_bytes,
    clave_coordenadas,
    con_cache,
    directorio_cache,
    rebasar_clima,
)

TZ_CL = timezone(timedelta(hours=-3))


class _Muestra(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre: str
    valor: int


class _ErrorPropio(RuntimeError):
    """Excepción de prueba para verificar preservación exacta al relanzar."""


def _clima_ejemplo() -> Clima:
    return Clima(
        fuente="open-meteo",
        horizonte_h=72,
        rafaga_max_kmh=64.5,
        hora_rafaga_max=datetime(2026, 1, 2, 3, 0, tzinfo=TZ_CL),
        precipitacion_total_mm=18.2,
        consultado_en=datetime(2026, 1, 1, 12, 0, tzinfo=UTC),
    )


def test_inactivo_llama_real_y_no_crea_directorio(tmp_path: Path) -> None:
    destino = tmp_path / "cache_demo"
    llamadas = 0

    def real() -> _Muestra:
        nonlocal llamadas
        llamadas += 1
        return _Muestra(nombre="en_vivo", valor=10)

    res = con_cache(
        "vision",
        "caso_1",
        real,
        _Muestra,
        activo=False,
        directorio=destino,
    )

    assert res == _Muestra(nombre="en_vivo", valor=10)
    assert llamadas == 1
    assert not destino.exists()


def test_activo_sin_cache_graba_y_segunda_llamada_reproduce(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    destino = tmp_path / "cache_demo"
    llamadas = 0

    def real() -> _Muestra:
        nonlocal llamadas
        llamadas += 1
        return _Muestra(nombre="grabado", valor=42)

    primera = con_cache(
        "vision",
        "clave_ok",
        real,
        _Muestra,
        activo=True,
        directorio=destino,
    )

    archivo = destino / "vision" / "clave_ok.json"
    assert archivo.is_file()
    assert _Muestra.model_validate_json(archivo.read_text(encoding="utf-8")) == primera
    assert llamadas == 1

    with caplog.at_level(logging.INFO, logger="app.ia.demo"):
        segunda = con_cache(
            "vision",
            "clave_ok",
            real,
            _Muestra,
            activo=True,
            directorio=destino,
        )

    assert segunda == primera
    assert llamadas == 1
    assert "DEMO: vision desde caché (clave_ok)" in caplog.text


def test_al_reproducir_solo_se_aplica_al_salir_de_cache(tmp_path: Path) -> None:
    transformar = lambda m: m.model_copy(update={"valor": m.valor + 100})

    primera = con_cache(
        "clima",
        "-33.406_-70.510",
        lambda: _Muestra(nombre="fresco", valor=7),
        _Muestra,
        al_reproducir=transformar,
        activo=True,
        directorio=tmp_path,
    )
    assert primera.valor == 7

    segunda = con_cache(
        "clima",
        "-33.406_-70.510",
        lambda: pytest.fail("No debería invocar real() con caché presente"),
        _Muestra,
        al_reproducir=transformar,
        activo=True,
        directorio=tmp_path,
    )
    assert segunda.valor == 107


def test_real_falla_con_default_valido_usa_default_y_transforma(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    carpeta = tmp_path / "verificacion"
    carpeta.mkdir(parents=True)
    default = _Muestra(nombre="escenario_base", valor=5)
    (carpeta / "_default.json").write_text(default.model_dump_json(indent=2), encoding="utf-8")

    def falla() -> _Muestra:
        raise _ErrorPropio("red caída")

    with caplog.at_level(logging.WARNING, logger="app.ia.demo"):
        res = con_cache(
            "verificacion",
            "sin_cache",
            falla,
            _Muestra,
            al_reproducir=lambda m: m.model_copy(update={"valor": m.valor * 2}),
            activo=True,
            directorio=tmp_path,
        )

    assert res == _Muestra(nombre="escenario_base", valor=10)
    assert "DEMO: verificacion falló (red caída); se usa el escenario por defecto" in caplog.text


def test_real_falla_sin_default_relanza_excepcion_original(tmp_path: Path) -> None:
    error_original = _ErrorPropio("timeout remoto")

    def falla() -> _Muestra:
        raise error_original

    with pytest.raises(_ErrorPropio) as exc_info:
        con_cache("vision", "inexistente", falla, _Muestra, activo=True, directorio=tmp_path)

    assert exc_info.value is error_original


def test_real_falla_con_default_invalido_relanza_excepcion_original(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    carpeta = tmp_path / "vision"
    carpeta.mkdir(parents=True)
    (carpeta / "_default.json").write_text('{"campo_extra": true}', encoding="utf-8")

    error_original = _ErrorPropio("servicio 503")

    def falla() -> _Muestra:
        raise error_original

    with caplog.at_level(logging.WARNING, logger="app.ia.demo"):
        with pytest.raises(_ErrorPropio) as exc_info:
            con_cache("vision", "inexistente", falla, _Muestra, activo=True, directorio=tmp_path)

    assert exc_info.value is error_original
    assert "_default" in caplog.text


def test_archivo_cache_corrupto_se_ignora_y_se_sobrescribe(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    carpeta = tmp_path / "vision"
    carpeta.mkdir(parents=True)
    archivo = carpeta / "corrupto.json"
    archivo.write_text("{json roto", encoding="utf-8")

    llamadas = 0

    def real() -> _Muestra:
        nonlocal llamadas
        llamadas += 1
        return _Muestra(nombre="recuperado", valor=99)

    with caplog.at_level(logging.WARNING, logger="app.ia.demo"):
        res = con_cache("vision", "corrupto", real, _Muestra, activo=True, directorio=tmp_path)

    assert res == _Muestra(nombre="recuperado", valor=99)
    assert llamadas == 1
    assert _Muestra.model_validate_json(archivo.read_text(encoding="utf-8")) == res
    assert "caché inválido" in caplog.text


def test_error_escritura_devuelve_resultado_real_y_limpia_temporal(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def replace_roto(src: object, dst: object) -> None:
        raise OSError("disco lleno")

    monkeypatch.setattr(os, "replace", replace_roto)

    with caplog.at_level(logging.WARNING, logger="app.ia.demo"):
        res = con_cache(
            "vision",
            "solo_lectura",
            lambda: _Muestra(nombre="ok_en_memoria", valor=3),
            _Muestra,
            activo=True,
            directorio=tmp_path,
        )

    assert res == _Muestra(nombre="ok_en_memoria", valor=3)
    assert "no se pudo guardar caché" in caplog.text
    carpeta = tmp_path / "vision"
    assert not (carpeta / "solo_lectura.json").exists()
    assert list(carpeta.glob("*.tmp")) == []


@pytest.mark.parametrize("tipo_invalido", ["", "../x", "a/b", "Vision", "clima-1", "clima\n"])
def test_tipo_invalido_lanza_value_error(tmp_path: Path, tipo_invalido: str) -> None:
    with pytest.raises(ValueError):
        con_cache(
            tipo_invalido,
            "clave_ok",
            lambda: _Muestra(nombre="x", valor=1),
            _Muestra,
            activo=True,
            directorio=tmp_path,
        )


@pytest.mark.parametrize("clave_invalida", ["", "../x", "a/b", "..", "a..b", ".", "clave con espacio", "ok\n"])
def test_clave_invalida_lanza_value_error(tmp_path: Path, clave_invalida: str) -> None:
    with pytest.raises(ValueError):
        con_cache(
            "vision",
            clave_invalida,
            lambda: _Muestra(nombre="x", valor=1),
            _Muestra,
            activo=True,
            directorio=tmp_path,
        )


def test_clave_bytes_estable_longitud_y_sensible_a_fronteras() -> None:
    k1 = clave_bytes(b"ab", b"c")
    k2 = clave_bytes(b"ab", b"c")
    k3 = clave_bytes(b"a", b"bc")

    assert k1 == k2
    assert len(k1) == 16
    assert all(c in "0123456789abcdef" for c in k1)
    assert k1 != k3


def test_clave_coordenadas_formato() -> None:
    assert clave_coordenadas(-33.40612, -70.51001) == "-33.406_-70.510"
    assert clave_coordenadas(0.0, 12.3456) == "0.000_12.346"


def test_rebasar_clima_desplaza_rafaga_conserva_zona_y_no_muta_original() -> None:
    original = _clima_ejemplo()
    ahora = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)

    rebasado = rebasar_clima(original, ahora=ahora)

    assert rebasado is not original
    assert rebasado.consultado_en == ahora
    assert rebasado.hora_rafaga_max == datetime(2026, 6, 2, 3, 0, tzinfo=TZ_CL)
    assert rebasado.hora_rafaga_max.tzinfo == TZ_CL
    assert rebasado.hora_rafaga_max - original.hora_rafaga_max == timedelta(days=151)
    assert rebasado.rafaga_max_kmh == original.rafaga_max_kmh
    assert rebasado.precipitacion_total_mm == original.precipitacion_total_mm
    # El modelo original permanece intacto.
    assert original.consultado_en == datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    assert original.hora_rafaga_max == datetime(2026, 1, 2, 3, 0, tzinfo=TZ_CL)


def test_con_cache_con_clima_y_rebasar_clima(tmp_path: Path) -> None:
    ahora_reproduccion = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
    clave = clave_coordenadas(-33.406, -70.510)

    grabado = con_cache(
        "clima",
        clave,
        _clima_ejemplo,
        Clima,
        al_reproducir=lambda c: rebasar_clima(c, ahora=ahora_reproduccion),
        activo=True,
        directorio=tmp_path,
    )
    assert grabado.consultado_en == datetime(2026, 1, 1, 12, 0, tzinfo=UTC)

    reproducido = con_cache(
        "clima",
        clave,
        lambda: pytest.fail("Debe leer Clima desde caché"),
        Clima,
        al_reproducir=lambda c: rebasar_clima(c, ahora=ahora_reproduccion),
        activo=True,
        directorio=tmp_path,
    )
    assert reproducido.consultado_en == ahora_reproduccion
    assert reproducido.hora_rafaga_max == datetime(2026, 6, 2, 3, 0, tzinfo=TZ_CL)


def test_directorio_cache_y_activo_por_defecto_desde_settings(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "demo_cache_dir", "mi_cache_relativa", raising=False)
    rel = directorio_cache()
    assert rel.is_absolute()
    assert rel.name == "mi_cache_relativa"
    assert rel.parent.name == "backend"

    absoluta = tmp_path / "cache_abs"
    monkeypatch.setattr(settings, "demo_cache_dir", str(absoluta), raising=False)
    assert directorio_cache() == absoluta

    monkeypatch.setattr(settings, "demo", True)
    res = con_cache("clima", "cfg", lambda: _Muestra(nombre="cfg", valor=1), _Muestra)
    assert res == _Muestra(nombre="cfg", valor=1)
    assert (absoluta / "clima" / "cfg.json").is_file()
