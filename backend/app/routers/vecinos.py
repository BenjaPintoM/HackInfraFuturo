"""Endpoints públicos de gamificación ciudadana (/api/vecinos/*, #61).

Nunca exponen números de teléfono: solo alias, nivel, puntos, insignias e historial.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.contrato import FilaRanking, PerfilVecino
from app.services.gamificacion import GamificacionService, get_gamificacion_service
from app.services.supabase_client import SupabaseAPIError

router = APIRouter(prefix="/api/vecinos", tags=["vecinos"])


@router.get("/ranking", response_model=list[FilaRanking])
def obtener_ranking(
    comuna_id: int | None = Query(default=None, ge=1),
    limit: int = Query(default=10, ge=1, le=50),
    service: GamificacionService = Depends(get_gamificacion_service),
) -> list[FilaRanking]:
    """Devuelve el top de vecinos por alias (sin teléfonos), opcionalmente filtrado por comuna."""
    try:
        return service.obtener_ranking(comuna_id=comuna_id, limite=limit)
    except SupabaseAPIError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.get("/perfil/{token}", response_model=PerfilVecino)
def obtener_perfil_vecino(
    token: str,
    service: GamificacionService = Depends(get_gamificacion_service),
) -> PerfilVecino:
    """Devuelve el perfil vecinal asociado a un token HMAC firmado (sin teléfono)."""
    try:
        perfil = service.obtener_perfil_por_token(token)
    except SupabaseAPIError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    if perfil is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No encontramos un perfil vecinal para ese enlace.",
        )
    return perfil
