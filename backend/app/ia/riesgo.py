"""Fórmula determinista de riesgo y asignación de jurisdicción.

El LLM solo entrega observaciones estructuradas (AnalisisVision); este módulo
calcula el índice de riesgo de forma reproducible y explicable.
"""

from __future__ import annotations

from app.contrato import (
    AnalisisVision,
    Clima,
    Contacto,
    Follaje,
    Jurisdiccion,
    NivelRiesgo,
    RiesgoDetalle,
)

# --- Tablas y umbrales de la fórmula --------------------------------------

BASE_CONTACTO: dict[Contacto, float] = {
    "contacto": 0.8,
    "cerca": 0.5,
    "despejado": 0.2,
}

AJUSTE_FOLLAJE: dict[Follaje, float] = {
    "denso": 0.1,
    "moderado": 0.05,
    "ralo": 0.0,
}

# Pares (umbral mínimo inclusivo en km/h, factor multiplicador), de mayor a menor.
UMBRALES_VIENTO: tuple[tuple[float, float], ...] = (
    (70.0, 2.0),
    (50.0, 1.6),
    (30.0, 1.2),
    (0.0, 1.0),
)

# Pares (umbral mínimo inclusivo en mm en 72 h, factor multiplicador), de mayor a menor.
UMBRALES_LLUVIA: tuple[tuple[float, float], ...] = (
    (20.0, 1.2),
    (5.0, 1.1),
    (0.0, 1.0),
)

UMBRAL_MEDIO: float = 0.5
UMBRAL_CRITICO: float = 1.0

ETIQUETAS_NIVEL: dict[NivelRiesgo, str] = {
    "bajo": "BAJO",
    "medio": "MEDIO",
    "critico": "CRÍTICO",
}


# --- Cálculo puro ---------------------------------------------------------


def factor_viento(rafaga_max_kmh: float) -> float:
    """Factor multiplicador según la ráfaga máxima pronosticada en 72 h."""
    for minimo, factor in UMBRALES_VIENTO:
        if rafaga_max_kmh >= minimo:
            return factor
    return 1.0


def factor_lluvia(precipitacion_total_mm: float) -> float:
    """Factor multiplicador según la precipitación acumulada en 72 h."""
    for minimo, factor in UMBRALES_LLUVIA:
        if precipitacion_total_mm >= minimo:
            return factor
    return 1.0


def clasificar_nivel(indice: float) -> NivelRiesgo:
    """Traduce el índice numérico al nivel de riesgo del contrato."""
    if indice >= UMBRAL_CRITICO:
        return "critico"
    if indice >= UMBRAL_MEDIO:
        return "medio"
    return "bajo"


def calcular_riesgo(analisis: AnalisisVision, clima: Clima) -> RiesgoDetalle:
    """Cruza el análisis visual con el clima y devuelve el desglose del riesgo."""
    if not analisis.escena_valida:
        raise ValueError(
            "No se puede calcular riesgo para una escena no válida (debe descartarse antes)"
        )

    puntaje_visual = round(
        BASE_CONTACTO[analisis.contacto] + AJUSTE_FOLLAJE[analisis.follaje],
        2,
    )
    fv = factor_viento(clima.rafaga_max_kmh)
    fl = factor_lluvia(clima.precipitacion_total_mm)
    indice = round(puntaje_visual * fv * fl, 2)

    return RiesgoDetalle(
        puntaje_visual=puntaje_visual,
        factor_viento=fv,
        factor_lluvia=fl,
        indice=indice,
        nivel=clasificar_nivel(indice),
    )


def determinar_jurisdiccion(analisis: AnalisisVision) -> Jurisdiccion:
    """Media tensión va a contratista eléctrica; el resto a cuadrilla municipal."""
    return "electrica" if analisis.tipo_linea == "media_tension" else "municipal"


DESCRIPCION_CONTACTO: dict[Contacto, str] = {
    "contacto": "vegetación en contacto con el tendido",
    "cerca": "vegetación a menos de 1 m del tendido",
    "despejado": "tendido despejado",
}


def explicar_riesgo(detalle: RiesgoDetalle, clima: Clima, analisis: AnalisisVision | None = None) -> str:
    """Genera una frase breve en español para el dashboard y el oficio."""
    etiqueta = ETIQUETAS_NIVEL[detalle.nivel]
    visual = (
        f"{DESCRIPCION_CONTACTO[analisis.contacto]}, follaje {analisis.follaje}"
        if analisis is not None
        else "puntaje visual"
    )
    return (
        f"Riesgo {etiqueta} ({detalle.indice:.2f}): "
        f"{visual} ({detalle.puntaje_visual:.2f}); "
        f"ráfagas de hasta {clima.rafaga_max_kmh:.1f} km/h (×{detalle.factor_viento:.1f}) "
        f"y {clima.precipitacion_total_mm:.1f} mm de lluvia (×{detalle.factor_lluvia:.1f}) "
        f"en {clima.horizonte_h} h."
    )
