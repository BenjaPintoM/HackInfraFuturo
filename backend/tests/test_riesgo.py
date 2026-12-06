"""Pruebas unitarias de la fórmula determinista de riesgo y jurisdicción."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.contrato import AnalisisVision, Clima, Contacto, Follaje, Ticket, TipoLinea
from app.ia.riesgo import (
    AJUSTE_FOLLAJE,
    BASE_CONTACTO,
    calcular_riesgo,
    clasificar_nivel,
    determinar_jurisdiccion,
    explicar_riesgo,
    factor_lluvia,
    factor_viento,
)

EJEMPLOS = Path(__file__).resolve().parents[2] / "contracts" / "ejemplos"
TZ_CL = timezone(timedelta(hours=-3))


def _analisis(
    *,
    escena_valida: bool = True,
    contacto: Contacto = "cerca",
    tipo_linea: TipoLinea = "media_tension",
    follaje: Follaje = "ralo",
) -> AnalisisVision:
    return AnalisisVision(
        escena_valida=escena_valida,
        contacto=contacto,
        tipo_linea=tipo_linea,
        follaje=follaje,
        confianza=0.85,
        descripcion="Escena de prueba",
        fotograma_principal=0,
    )


def _clima(*, rafaga: float = 20.0, lluvia: float = 0.0) -> Clima:
    return Clima(
        rafaga_max_kmh=rafaga,
        hora_rafaga_max=datetime(2026, 12, 7, 15, 0, tzinfo=TZ_CL),
        precipitacion_total_mm=lluvia,
        consultado_en=datetime(2026, 12, 6, 10, 0, tzinfo=TZ_CL),
    )


@pytest.mark.parametrize("archivo", ["ticket_critico.json", "ticket_bajo.json"])
def test_reproduce_ejemplos_del_contrato(archivo: str) -> None:
    ticket = Ticket.model_validate_json((EJEMPLOS / archivo).read_text())
    assert ticket.analisis is not None
    assert ticket.clima is not None
    assert ticket.riesgo_detalle is not None
    assert ticket.jurisdiccion is not None

    detalle = calcular_riesgo(ticket.analisis, ticket.clima)
    jurisdiccion = determinar_jurisdiccion(ticket.analisis)

    assert detalle == ticket.riesgo_detalle
    assert detalle.nivel == ticket.riesgo
    assert jurisdiccion == ticket.jurisdiccion


@pytest.mark.parametrize(
    "rafaga, esperado",
    [
        (0.0, 1.0),
        (29.9, 1.0),
        (30.0, 1.2),
        (49.9, 1.2),
        (50.0, 1.6),
        (69.9, 1.6),
        (70.0, 2.0),
        (110.0, 2.0),
    ],
)
def test_bordes_factor_viento(rafaga: float, esperado: float) -> None:
    assert factor_viento(rafaga) == esperado
    detalle = calcular_riesgo(_analisis(), _clima(rafaga=rafaga, lluvia=0.0))
    assert detalle.factor_viento == esperado


@pytest.mark.parametrize(
    "lluvia, esperado",
    [
        (0.0, 1.0),
        (4.9, 1.0),
        (5.0, 1.1),
        (19.9, 1.1),
        (20.0, 1.2),
        (85.0, 1.2),
    ],
)
def test_bordes_factor_lluvia(lluvia: float, esperado: float) -> None:
    assert factor_lluvia(lluvia) == esperado
    detalle = calcular_riesgo(_analisis(), _clima(rafaga=10.0, lluvia=lluvia))
    assert detalle.factor_lluvia == esperado


def test_bordes_nivel_en_indices_0_5_y_1_0() -> None:
    # Borde 0.5: 0.48 -> bajo; 0.50 -> medio
    bajo = calcular_riesgo(
        _analisis(contacto="despejado", follaje="denso"),  # 0.3
        _clima(rafaga=55.0, lluvia=0.0),  # 1.6 × 1.0 -> 0.48
    )
    assert bajo.indice == 0.48
    assert bajo.nivel == "bajo"

    medio_exacto = calcular_riesgo(
        _analisis(contacto="cerca", follaje="ralo"),  # 0.5
        _clima(rafaga=10.0, lluvia=0.0),  # 1.0 × 1.0 -> 0.50
    )
    assert medio_exacto.indice == 0.5
    assert medio_exacto.nivel == "medio"

    # Borde 1.0: 0.99 -> medio; 1.00 -> critico
    casi_critico = calcular_riesgo(
        _analisis(contacto="contacto", follaje="denso"),  # 0.9
        _clima(rafaga=10.0, lluvia=10.0),  # 1.0 × 1.1 -> 0.99
    )
    assert casi_critico.indice == 0.99
    assert casi_critico.nivel == "medio"

    critico_exacto = calcular_riesgo(
        _analisis(contacto="cerca", follaje="ralo"),  # 0.5
        _clima(rafaga=75.0, lluvia=0.0),  # 2.0 × 1.0 -> 1.00
    )
    assert critico_exacto.indice == 1.0
    assert critico_exacto.nivel == "critico"

    assert clasificar_nivel(0.49) == "bajo"
    assert clasificar_nivel(0.5) == "medio"
    assert clasificar_nivel(0.99) == "medio"
    assert clasificar_nivel(1.0) == "critico"


def test_puntaje_visual_sin_ruido_de_punto_flotante() -> None:
    detalle_despejado_denso = calcular_riesgo(
        _analisis(contacto="despejado", follaje="denso"),
        _clima(rafaga=0.0, lluvia=0.0),
    )
    assert detalle_despejado_denso.puntaje_visual == 0.3

    detalle_contacto_denso = calcular_riesgo(
        _analisis(contacto="contacto", follaje="denso"),
        _clima(rafaga=0.0, lluvia=0.0),
    )
    assert detalle_contacto_denso.puntaje_visual == 0.9


def test_despejado_nunca_da_critico() -> None:
    """Propiedad: un tendido despejado nunca alcanza riesgo crítico bajo ningún clima."""
    rafagas = [0.0, 29.9, 30.0, 49.9, 50.0, 69.9, 70.0, 150.0]
    lluvias = [0.0, 4.9, 5.0, 19.9, 20.0, 100.0]

    for follaje in AJUSTE_FOLLAJE:
        for rafaga in rafagas:
            for lluvia in lluvias:
                detalle = calcular_riesgo(
                    _analisis(contacto="despejado", follaje=follaje),
                    _clima(rafaga=rafaga, lluvia=lluvia),
                )
                assert detalle.nivel != "critico"
                assert detalle.indice < 1.0


def test_escena_invalida_lanza_value_error() -> None:
    datos = json.loads((EJEMPLOS / "ticket_descartado.json").read_text())
    analisis_invalido = AnalisisVision.model_validate(datos["analisis"])

    with pytest.raises(ValueError, match="escena no válida"):
        calcular_riesgo(analisis_invalido, _clima())


@pytest.mark.parametrize(
    "tipo_linea, esperada",
    [
        ("media_tension", "electrica"),
        ("baja_tension", "municipal"),
        ("telecomunicaciones", "municipal"),
        ("desconocida", "municipal"),
    ],
)
def test_jurisdiccion_para_los_cuatro_tipos_de_linea(
    tipo_linea: TipoLinea, esperada: str
) -> None:
    assert determinar_jurisdiccion(_analisis(tipo_linea=tipo_linea)) == esperada


def test_explicar_riesgo_usa_datos_disponibles() -> None:
    ticket = Ticket.model_validate_json((EJEMPLOS / "ticket_critico.json").read_text())
    assert ticket.riesgo_detalle is not None
    assert ticket.clima is not None

    texto = explicar_riesgo(ticket.riesgo_detalle, ticket.clima)
    assert "CRÍTICO" in texto
    assert "1.73" in texto
    assert "68.4 km/h" in texto
    assert "22.1 mm" in texto
    assert "72 h" in texto

    con_analisis = explicar_riesgo(ticket.riesgo_detalle, ticket.clima, ticket.analisis)
    assert "en contacto con el tendido" in con_analisis
    assert "follaje denso" in con_analisis


def test_tablas_base_cubren_todos_los_valores() -> None:
    assert set(BASE_CONTACTO) == {"contacto", "cerca", "despejado"}
    assert set(AJUSTE_FOLLAJE) == {"denso", "moderado", "ralo"}
