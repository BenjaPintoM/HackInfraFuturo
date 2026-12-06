"""Verifica que JSON Schema, modelos Pydantic y ejemplos estén alineados.

Correr desde la raíz del repo:
    uv run --with pydantic --with jsonschema --with pytest pytest contracts/python
"""

import json
import sys
import typing
from pathlib import Path

import jsonschema
import pytest
from pydantic import ValidationError

RAIZ = Path(__file__).resolve().parents[2]  # contracts/
sys.path.insert(0, str(RAIZ / "python"))

import contrato as c  # noqa: E402

SCHEMA = json.loads((RAIZ / "contrato.schema.json").read_text())
EJEMPLOS = RAIZ / "ejemplos"

# ejemplo -> ($def del schema, modelo Pydantic)
CASOS = {
    "analisis_vision_mistral.json": ("AnalisisVision", c.AnalisisVision),
    "verificacion_despeje.json": ("VerificacionDespeje", c.VerificacionDespeje),
    "ticket_critico.json": ("Ticket", c.Ticket),
    "ticket_bajo.json": ("Ticket", c.Ticket),
    "ticket_recibido.json": ("Ticket", c.Ticket),
    "ticket_descartado.json": ("Ticket", c.Ticket),
    "ticket_publico.json": ("TicketPublico", c.TicketPublico),
    "perfil_vecino.json": ("PerfilVecino", c.PerfilVecino),
}


def validador(nombre_def: str) -> jsonschema.Draft202012Validator:
    sub = {"$ref": f"#/$defs/{nombre_def}", "$defs": SCHEMA["$defs"]}
    return jsonschema.Draft202012Validator(
        sub, format_checker=jsonschema.Draft202012Validator.FORMAT_CHECKER
    )


def test_schema_es_valido():
    jsonschema.Draft202012Validator.check_schema(SCHEMA)


def test_todos_los_ejemplos_tienen_caso():
    assert {p.name for p in EJEMPLOS.glob("*.json")} == set(CASOS)


@pytest.mark.parametrize("archivo", CASOS)
def test_ejemplo_cumple_schema_y_pydantic(archivo):
    nombre_def, modelo = CASOS[archivo]
    datos = json.loads((EJEMPLOS / archivo).read_text())
    validador(nombre_def).validate(datos)
    modelo.model_validate(datos)


@pytest.mark.parametrize(
    "nombre_def, alias",
    [
        ("EstadoTicket", c.EstadoTicket),
        ("Contacto", c.Contacto),
        ("TipoLinea", c.TipoLinea),
        ("Follaje", c.Follaje),
        ("NivelRiesgo", c.NivelRiesgo),
        ("Jurisdiccion", c.Jurisdiccion),
        ("InsigniaCodigo", c.InsigniaCodigo),
        ("TipoEventoPuntos", c.TipoEventoPuntos),
    ],
)
def test_enums_coinciden(nombre_def, alias):
    assert list(typing.get_args(alias)) == SCHEMA["$defs"][nombre_def]["enum"]


@pytest.mark.parametrize(
    "nombre_def, modelo",
    [
        ("AnalisisVision", c.AnalisisVision),
        ("VerificacionDespeje", c.VerificacionDespeje),
        ("Clima", c.Clima),
        ("RiesgoDetalle", c.RiesgoDetalle),
        ("Ticket", c.Ticket),
        ("TicketPublico", c.TicketPublico),
        ("Insignia", c.Insignia),
        ("EventoPuntos", c.EventoPuntos),
        ("FilaRanking", c.FilaRanking),
        ("PerfilVecino", c.PerfilVecino),
    ],
)
def test_campos_coinciden(nombre_def, modelo):
    d = SCHEMA["$defs"][nombre_def]
    assert set(modelo.model_fields) == set(d["properties"]) == set(d["required"])


def test_campo_extra_se_rechaza_en_ambos():
    datos = json.loads((EJEMPLOS / "analisis_vision_mistral.json").read_text())
    datos["riesgo"] = "critico"  # el LLM no decide el riesgo
    with pytest.raises(jsonschema.ValidationError):
        validador("AnalisisVision").validate(datos)
    with pytest.raises(ValidationError):
        c.AnalisisVision.model_validate(datos)


def test_telefono_debe_ser_e164():
    datos = json.loads((EJEMPLOS / "ticket_recibido.json").read_text())
    datos["reporter_phone"] = "whatsapp:+56911112222"
    with pytest.raises(jsonschema.ValidationError):
        validador("Ticket").validate(datos)
    with pytest.raises(ValidationError):
        c.Ticket.model_validate(datos)


def test_transiciones_cubren_todos_los_estados():
    estados = set(typing.get_args(c.EstadoTicket))
    assert set(c.TRANSICIONES) == estados
    for destinos in c.TRANSICIONES.values():
        assert set(destinos) <= estados


def test_flujo_feliz_y_transiciones_invalidas():
    flujo = ["recibido", "analizado", "aprobado", "despachado", "cerrado"]
    for desde, hacia in zip(flujo, flujo[1:]):
        c.validar_transicion(desde, hacia)
    c.validar_transicion("recibido", "descartado")
    for desde, hacia in [
        ("recibido", "aprobado"),  # no se aprueba sin análisis
        ("analizado", "despachado"),  # no se despacha sin aprobación
        ("cerrado", "recibido"),
        ("descartado", "analizado"),
    ]:
        with pytest.raises(c.TransicionInvalida):
            c.validar_transicion(desde, hacia)


def test_a_publico_no_expone_datos_personales():
    t = c.Ticket.model_validate_json((EJEMPLOS / "ticket_critico.json").read_text())
    publico = t.a_publico().model_dump(mode="json")
    assert "reporter_phone" not in publico
    assert "analisis" not in publico
    validador("TicketPublico").validate(publico)
