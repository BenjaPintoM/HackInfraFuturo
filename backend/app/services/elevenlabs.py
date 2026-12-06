"""Servicio de llamadas salientes con ElevenLabs Conversational AI + Twilio."""

from __future__ import annotations

import logging
from typing import Any, Protocol

import httpx

from app.config import settings
from app.contrato import Ticket

logger = logging.getLogger(__name__)

ELEVENLABS_OUTBOUND_URL = "https://api.elevenlabs.io/v1/convai/twilio/outbound-call"


class VoiceDispatcher(Protocol):
    def disparar_llamada_despacho(
        self,
        ticket: Ticket,
        to_number: str | None = None,
    ) -> dict[str, Any]: ...


def build_dynamic_variables(ticket: Ticket) -> dict[str, str]:
    """Construye las variables dinámicas que usa el prompt del agente en ElevenLabs."""
    direccion = ticket.direccion or f"{ticket.lat:.5f}, {ticket.lng:.5f}"
    riesgo = ticket.riesgo or "critico"
    jurisdiccion = ticket.jurisdiccion or "electrica"
    descripcion = (
        ticket.analisis.descripcion
        if ticket.analisis is not None
        else "Rama en riesgo sobre tendido eléctrico"
    )
    rafaga_max_kmh = (
        f"{ticket.clima.rafaga_max_kmh:.1f}"
        if ticket.clima is not None
        else "sin dato"
    )
    # Empresa sugerida para el despacho si aún no fue asignada en el ticket
    empresa_id = ticket.empresa_id if ticket.empresa_id is not None else (
        2 if jurisdiccion == "electrica" else 1
    )
    return {
        "ticket_id": str(ticket.id),
        "direccion": direccion,
        "riesgo": riesgo,
        "jurisdiccion": jurisdiccion,
        "descripcion": descripcion,
        "rafaga_max_kmh": rafaga_max_kmh,
        "empresa_id": str(empresa_id),
    }


class ElevenLabsVoiceService:
    def __init__(
        self,
        api_key: str | None = None,
        agent_id: str | None = None,
        agent_phone_number_id: str | None = None,
        default_to_number: str | None = None,
        timeout: float = 15.0,
    ) -> None:
        self.api_key = api_key if api_key is not None else settings.elevenlabs_api_key
        self.agent_id = agent_id if agent_id is not None else settings.elevenlabs_agent_id
        self.agent_phone_number_id = (
            agent_phone_number_id
            if agent_phone_number_id is not None
            else settings.elevenlabs_agent_phone_number_id
        )
        self.default_to_number = (
            default_to_number
            if default_to_number is not None
            else settings.jefe_cuadrilla_phone
        )
        self.timeout = timeout

    def is_configured(self, to_number: str | None = None) -> bool:
        target = to_number or self.default_to_number
        return bool(
            self.api_key
            and self.agent_id
            and self.agent_phone_number_id
            and target
        )

    def disparar_llamada_despacho(
        self,
        ticket: Ticket,
        to_number: str | None = None,
    ) -> dict[str, Any]:
        """Dispara una llamada saliente vía ElevenLabs + Twilio para despachar el ticket.

        No lanza excepciones no controladas para no tumbar BackgroundTasks; devuelve
        un diccionario con el resultado (`triggered`, `reason` o `response`).
        """
        target = to_number or self.default_to_number
        if not self.is_configured(target):
            logger.warning(
                "ElevenLabs no configurado; se omite llamada para ticket #%s.",
                ticket.id,
            )
            return {"triggered": False, "reason": "unconfigured"}

        payload = {
            "agent_id": self.agent_id,
            "agent_phone_number_id": self.agent_phone_number_id,
            "to_number": target,
            "conversation_initiation_client_data": {
                "dynamic_variables": build_dynamic_variables(ticket),
            },
        }
        headers = {
            "xi-api-key": self.api_key,
            "Content-Type": "application/json",
        }
        try:
            resp = httpx.post(
                ELEVENLABS_OUTBOUND_URL,
                json=payload,
                headers=headers,
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json() if resp.content else {}
            logger.info(
                "Llamada de ElevenLabs disparada para ticket #%s hacia %s.",
                ticket.id,
                target,
            )
            return {"triggered": True, "response": data}
        except httpx.HTTPError as exc:
            logger.error(
                "Error disparando llamada de ElevenLabs para ticket #%s: %s",
                ticket.id,
                exc,
            )
            return {"triggered": False, "reason": str(exc)}


def get_voice_dispatcher() -> VoiceDispatcher:
    return ElevenLabsVoiceService()
