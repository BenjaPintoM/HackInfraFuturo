"""Verificación de sesiones de Supabase Auth y autorización por rol (#51)."""

from __future__ import annotations

import hashlib
import hmac
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Collection
from dataclasses import dataclass
from typing import Literal, Protocol, get_args

import httpx
from fastapi import Depends, Header, HTTPException, status

from app.config import settings
from app.services.supabase_client import SupabaseAPIError, SupabaseConfigError

Rol = Literal[
    "ciudadano",
    "inspector_municipal",
    "admin_municipal",
    "jefe_cuadrilla",
    "operario_poda",
]

_ROLES_VALIDOS: frozenset[str] = frozenset(get_args(Rol))
_MAX_CACHE_ENTRADAS = 256


@dataclass(frozen=True)
class Usuario:
    """Usuario autenticado a partir de un JWT de Supabase Auth y su fila en `public.profiles`."""

    id: str
    email: str | None
    role: Rol
    comuna_id: int | None
    empresa_id: int | None


class VerificadorSesion(Protocol):
    """Contrato para resolver un access token de Supabase en un `Usuario`."""

    def usuario(self, token: str) -> Usuario | None: ...


class SupabaseVerificadorSesion:
    """Verifica access tokens contra Supabase Auth y consulta el perfil en PostgREST."""

    def __init__(
        self,
        base_url: str | None = None,
        anon_key: str | None = None,
        service_role_key: str | None = None,
        timeout: float = 8.0,
        ttl_s: float = 60.0,
        reloj: Callable[[], float] = time.monotonic,
    ) -> None:
        self._base_url = base_url
        self._anon_key = anon_key
        self._service_role_key = service_role_key
        self.timeout = timeout
        self.ttl_s = ttl_s
        self._reloj = reloj
        self._cache: OrderedDict[str, tuple[float, Usuario | None]] = OrderedDict()
        self._lock = threading.Lock()

    def _config(self) -> tuple[str, str, str]:
        base_url = (
            self._base_url if self._base_url is not None else settings.supabase_url
        ).rstrip("/")
        anon_key = self._anon_key if self._anon_key is not None else settings.supabase_anon_key
        service_role_key = (
            self._service_role_key
            if self._service_role_key is not None
            else settings.supabase_service_role_key
        )
        return base_url, anon_key, service_role_key

    @staticmethod
    def _clave_cache(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def _leer_cache(self, clave: str, ahora: float) -> tuple[bool, Usuario | None]:
        with self._lock:
            entrada = self._cache.get(clave)
            if entrada is None:
                return False, None
            expira_en, valor = entrada
            if ahora < expira_en:
                return True, valor
            del self._cache[clave]
            return False, None

    def _guardar_cache(self, clave: str, ahora: float, valor: Usuario | None) -> None:
        if self.ttl_s <= 0:
            return
        with self._lock:
            if clave in self._cache:
                self._cache.move_to_end(clave)
            self._cache[clave] = (ahora + self.ttl_s, valor)
            while len(self._cache) > _MAX_CACHE_ENTRADAS:
                self._cache.popitem(last=False)

    def usuario(self, token: str) -> Usuario | None:
        """Valida el JWT en Supabase Auth y obtiene el rol y alcance desde `public.profiles`."""
        if not token or not token.strip():
            return None

        clave = self._clave_cache(token)
        ahora = self._reloj()
        hit, valor_cacheado = self._leer_cache(clave, ahora)
        if hit:
            return valor_cacheado

        base_url, anon_key, service_role_key = self._config()
        auth_apikey = anon_key or service_role_key
        if not base_url or not auth_apikey:
            raise SupabaseConfigError(
                "SUPABASE_URL y una clave de Supabase deben estar configurados."
            )

        resultado = self._consultar_supabase(
            token=token,
            base_url=base_url,
            auth_apikey=auth_apikey,
            service_role_key=service_role_key,
        )
        self._guardar_cache(clave, ahora, resultado)
        return resultado

    def _consultar_supabase(
        self,
        *,
        token: str,
        base_url: str,
        auth_apikey: str,
        service_role_key: str,
    ) -> Usuario | None:
        try:
            resp_auth = httpx.get(
                f"{base_url}/auth/v1/user",
                headers={
                    "apikey": auth_apikey,
                    "Authorization": f"Bearer {token}",
                },
                timeout=self.timeout,
            )
        except httpx.HTTPError as exc:
            raise SupabaseAPIError(f"Error consultando sesión en Supabase Auth: {exc}") from exc

        if resp_auth.status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN):
            return None

        try:
            resp_auth.raise_for_status()
        except httpx.HTTPError as exc:
            raise SupabaseAPIError(
                f"Supabase Auth devolvió HTTP {resp_auth.status_code}."
            ) from exc

        try:
            auth_data = resp_auth.json()
        except ValueError as exc:
            raise SupabaseAPIError("Respuesta JSON inválida de Supabase Auth.") from exc

        if not isinstance(auth_data, dict):
            raise SupabaseAPIError("Formato inesperado de respuesta en Supabase Auth.")

        user_id = auth_data.get("id")
        if not isinstance(user_id, str) or not user_id:
            return None
        email_raw = auth_data.get("email")
        email = email_raw if isinstance(email_raw, str) else None

        if not service_role_key:
            raise SupabaseConfigError(
                "SUPABASE_SERVICE_ROLE_KEY debe estar configurado para consultar perfiles."
            )

        try:
            resp_profile = httpx.get(
                f"{base_url}/rest/v1/profiles",
                params={
                    "id": f"eq.{user_id}",
                    "select": "role,comuna_id,empresa_id",
                },
                headers={
                    "apikey": service_role_key,
                    "Authorization": f"Bearer {service_role_key}",
                },
                timeout=self.timeout,
            )
            resp_profile.raise_for_status()
        except httpx.HTTPError as exc:
            raise SupabaseAPIError(f"Error consultando perfil de usuario: {exc}") from exc

        try:
            rows = resp_profile.json()
        except ValueError as exc:
            raise SupabaseAPIError("Respuesta JSON inválida al consultar perfiles.") from exc

        if not isinstance(rows, list):
            raise SupabaseAPIError("Formato inesperado al consultar perfiles en Supabase.")
        if not rows or not isinstance(rows[0], dict):
            return None

        perfil = rows[0]
        role = perfil.get("role")
        if not isinstance(role, str) or role not in _ROLES_VALIDOS:
            return None

        comuna_id = perfil.get("comuna_id")
        empresa_id = perfil.get("empresa_id")
        return Usuario(
            id=user_id,
            email=email,
            role=role,  # type: ignore[arg-type]
            comuna_id=comuna_id if isinstance(comuna_id, int) and not isinstance(comuna_id, bool) else None,
            empresa_id=empresa_id if isinstance(empresa_id, int) and not isinstance(empresa_id, bool) else None,
        )


_VERIFICADOR_SESION: SupabaseVerificadorSesion = SupabaseVerificadorSesion()


def get_verificador_sesion() -> VerificadorSesion:
    """Devuelve la instancia única del verificador de sesiones de Supabase."""
    return _VERIFICADOR_SESION


def _extraer_bearer_token(authorization: str) -> str:
    partes = authorization.strip().split(None, 1)
    if len(partes) != 2 or partes[0].lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Header Authorization inválido. Usa 'Bearer <token>'.",
        )
    token = partes[1].strip()
    if not token or any(ch.isspace() for ch in token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Header Authorization inválido. Usa 'Bearer <token>'.",
        )
    return token


def autorizar(
    roles: Collection[Rol],
    *,
    authorization: str | None,
    x_tool_secret: str | None,
    verificador: VerificadorSesion,
) -> Usuario | None:
    """Autoriza una petición mediante `X-Tool-Secret` o JWT de Supabase con rol permitido."""
    if x_tool_secret is not None:
        expected = settings.tool_secret
        if expected and not hmac.compare_digest(x_tool_secret, expected):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Header X-Tool-Secret inválido.",
            )
        return None

    if authorization is not None:
        token = _extraer_bearer_token(authorization)
        try:
            usuario = verificador.usuario(token)
        except SupabaseConfigError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc
        except SupabaseAPIError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=str(exc),
            ) from exc

        if usuario is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Sesión inválida o expirada.",
            )
        if usuario.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Tu rol ({usuario.role}) no puede realizar esta acción.",
            )
        return usuario

    if settings.tool_secret:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Falta X-Tool-Secret o una sesión válida.",
        )
    return None


def requiere(*roles: Rol) -> Callable[..., Usuario | None]:
    """Fábrica de dependencias FastAPI que valida `X-Tool-Secret` o sesión con rol permitido."""
    roles_permitidos = frozenset(roles)

    def _dependencia(
        authorization: str | None = Header(default=None),
        x_tool_secret: str | None = Header(default=None, alias="X-Tool-Secret"),
        verificador: VerificadorSesion = Depends(get_verificador_sesion),
    ) -> Usuario | None:
        return autorizar(
            roles_permitidos,
            authorization=authorization,
            x_tool_secret=x_tool_secret,
            verificador=verificador,
        )

    return _dependencia
