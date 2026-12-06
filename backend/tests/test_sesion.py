"""Tests offline para verificación de sesión Supabase y autorización por rol (#51)."""

from __future__ import annotations

import hashlib

import httpx
import pytest
import respx
from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.config import settings
from app.services.sesion import (
    SupabaseVerificadorSesion,
    Usuario,
    autorizar,
    get_verificador_sesion,
    requiere,
)
from app.services.supabase_client import SupabaseAPIError, SupabaseConfigError

BASE_URL = "https://demo.supabase.co"
ANON_KEY = "anon-key-demo"
SERVICE_KEY = "service-role-key-demo"


class FakeVerificador:
    """Verificador en memoria para probar `autorizar` y `requiere` sin HTTP."""

    def __init__(
        self,
        usuarios: dict[str, Usuario | None] | None = None,
        error: Exception | None = None,
    ) -> None:
        self.usuarios = usuarios or {}
        self.error = error
        self.tokens_consultados: list[str] = []

    def usuario(self, token: str) -> Usuario | None:
        self.tokens_consultados.append(token)
        if self.error is not None:
            raise self.error
        return self.usuarios.get(token)


def _admin_usuario() -> Usuario:
    return Usuario(
        id="11111111-1111-1111-1111-111111111111",
        email="admin@muni.cl",
        role="admin_municipal",
        comuna_id=1,
        empresa_id=None,
    )


def _jefe_usuario() -> Usuario:
    return Usuario(
        id="22222222-2222-2222-2222-222222222222",
        email="jefe@cuadrilla.cl",
        role="jefe_cuadrilla",
        comuna_id=None,
        empresa_id=7,
    )


# ---------------------------------------------------------------------------
# SupabaseVerificadorSesion (con respx, 100% offline)
# ---------------------------------------------------------------------------


def test_constructor_no_valida_configuracion(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "supabase_url", "")
    monkeypatch.setattr(settings, "supabase_anon_key", "")
    monkeypatch.setattr(settings, "supabase_service_role_key", "")

    verificador = SupabaseVerificadorSesion()
    assert isinstance(verificador, SupabaseVerificadorSesion)
    assert get_verificador_sesion() is get_verificador_sesion()


@respx.mock
def test_verificador_token_valido_y_headers() -> None:
    uid = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    auth_route = respx.get(f"{BASE_URL}/auth/v1/user").mock(
        return_value=httpx.Response(200, json={"id": uid, "email": "admin@muni.cl"})
    )
    profile_route = respx.get(
        f"{BASE_URL}/rest/v1/profiles",
        params={"id": f"eq.{uid}", "select": "role,comuna_id,empresa_id"},
    ).mock(
        return_value=httpx.Response(
            200,
            json=[{"role": "admin_municipal", "comuna_id": 12, "empresa_id": None}],
        )
    )

    verificador = SupabaseVerificadorSesion(
        base_url=BASE_URL,
        anon_key=ANON_KEY,
        service_role_key=SERVICE_KEY,
    )
    usuario = verificador.usuario("jwt-super-valido")

    assert usuario == Usuario(
        id=uid,
        email="admin@muni.cl",
        role="admin_municipal",
        comuna_id=12,
        empresa_id=None,
    )
    assert auth_route.call_count == 1
    assert profile_route.call_count == 1

    auth_req = auth_route.calls.last.request
    assert auth_req.headers["apikey"] == ANON_KEY
    assert auth_req.headers["authorization"] == "Bearer jwt-super-valido"

    profile_req = profile_route.calls.last.request
    assert profile_req.headers["apikey"] == SERVICE_KEY
    assert profile_req.headers["authorization"] == f"Bearer {SERVICE_KEY}"


@respx.mock
def test_verificador_usa_service_role_en_auth_si_falta_anon_key() -> None:
    uid = "bbbbbbbb-1111-2222-3333-444444444444"
    auth_route = respx.get(f"{BASE_URL}/auth/v1/user").mock(
        return_value=httpx.Response(200, json={"id": uid, "email": "jefe@contratista.cl"})
    )
    respx.get(f"{BASE_URL}/rest/v1/profiles").mock(
        return_value=httpx.Response(
            200,
            json=[{"role": "jefe_cuadrilla", "comuna_id": None, "empresa_id": 5}],
        )
    )

    verificador = SupabaseVerificadorSesion(
        base_url=BASE_URL,
        anon_key="",
        service_role_key=SERVICE_KEY,
    )
    usuario = verificador.usuario("jwt-sin-anon")

    assert usuario is not None
    assert usuario.role == "jefe_cuadrilla"
    assert usuario.empresa_id == 5
    assert auth_route.calls.last.request.headers["apikey"] == SERVICE_KEY


@respx.mock
@pytest.mark.parametrize("status_code", [401, 403])
def test_verificador_auth_401_o_403_devuelve_none(status_code: int) -> None:
    respx.get(f"{BASE_URL}/auth/v1/user").mock(return_value=httpx.Response(status_code))
    profile_route = respx.get(f"{BASE_URL}/rest/v1/profiles").mock(
        return_value=httpx.Response(200, json=[])
    )

    verificador = SupabaseVerificadorSesion(
        base_url=BASE_URL,
        anon_key=ANON_KEY,
        service_role_key=SERVICE_KEY,
    )
    assert verificador.usuario("jwt-expirado") is None
    assert profile_route.call_count == 0


@respx.mock
def test_verificador_perfil_inexistente_devuelve_none() -> None:
    uid = "cccccccc-1111-2222-3333-444444444444"
    respx.get(f"{BASE_URL}/auth/v1/user").mock(
        return_value=httpx.Response(200, json={"id": uid, "email": "sinperfil@muni.cl"})
    )
    respx.get(f"{BASE_URL}/rest/v1/profiles").mock(return_value=httpx.Response(200, json=[]))

    verificador = SupabaseVerificadorSesion(
        base_url=BASE_URL,
        anon_key=ANON_KEY,
        service_role_key=SERVICE_KEY,
    )
    assert verificador.usuario("jwt-sin-perfil") is None


@respx.mock
def test_verificador_auth_500_lanza_api_error() -> None:
    respx.get(f"{BASE_URL}/auth/v1/user").mock(return_value=httpx.Response(500, text="boom"))

    verificador = SupabaseVerificadorSesion(
        base_url=BASE_URL,
        anon_key=ANON_KEY,
        service_role_key=SERVICE_KEY,
    )
    with pytest.raises(SupabaseAPIError):
        verificador.usuario("jwt-500")


@respx.mock
def test_verificador_profiles_500_lanza_api_error() -> None:
    uid = "dddddddd-1111-2222-3333-444444444444"
    respx.get(f"{BASE_URL}/auth/v1/user").mock(
        return_value=httpx.Response(200, json={"id": uid, "email": "x@muni.cl"})
    )
    respx.get(f"{BASE_URL}/rest/v1/profiles").mock(return_value=httpx.Response(500, text="db down"))

    verificador = SupabaseVerificadorSesion(
        base_url=BASE_URL,
        anon_key=ANON_KEY,
        service_role_key=SERVICE_KEY,
    )
    with pytest.raises(SupabaseAPIError):
        verificador.usuario("jwt-profile-500")


@respx.mock
def test_verificador_error_de_red_lanza_api_error() -> None:
    respx.get(f"{BASE_URL}/auth/v1/user").mock(side_effect=httpx.ConnectError("sin red"))

    verificador = SupabaseVerificadorSesion(
        base_url=BASE_URL,
        anon_key=ANON_KEY,
        service_role_key=SERVICE_KEY,
    )
    with pytest.raises(SupabaseAPIError):
        verificador.usuario("jwt-red")


def test_verificador_sin_config_lanza_config_error() -> None:
    verificador_sin_url = SupabaseVerificadorSesion(
        base_url="",
        anon_key=ANON_KEY,
        service_role_key=SERVICE_KEY,
    )
    with pytest.raises(SupabaseConfigError):
        verificador_sin_url.usuario("jwt-cualquiera")

    verificador_sin_keys = SupabaseVerificadorSesion(
        base_url=BASE_URL,
        anon_key="",
        service_role_key="",
    )
    with pytest.raises(SupabaseConfigError):
        verificador_sin_keys.usuario("jwt-cualquiera")


@respx.mock
def test_verificador_sin_service_role_para_perfil_lanza_config_error() -> None:
    uid = "eeeeeeee-1111-2222-3333-444444444444"
    respx.get(f"{BASE_URL}/auth/v1/user").mock(
        return_value=httpx.Response(200, json={"id": uid, "email": "a@muni.cl"})
    )

    verificador = SupabaseVerificadorSesion(
        base_url=BASE_URL,
        anon_key=ANON_KEY,
        service_role_key="",
    )
    with pytest.raises(SupabaseConfigError):
        verificador.usuario("jwt-sin-srv")


# ---------------------------------------------------------------------------
# Caché en memoria (TTL, resultados None, sha256, límite de 256 entradas)
# ---------------------------------------------------------------------------


@respx.mock
def test_cache_evita_http_repetido_expira_con_ttl_y_hashea_token() -> None:
    uid = "12121212-1111-2222-3333-444444444444"
    token = "jwt-secreto-no-guardar-en-claro"
    ahora = [100.0]

    auth_route = respx.get(f"{BASE_URL}/auth/v1/user").mock(
        return_value=httpx.Response(200, json={"id": uid, "email": "admin@muni.cl"})
    )
    profile_route = respx.get(f"{BASE_URL}/rest/v1/profiles").mock(
        return_value=httpx.Response(
            200,
            json=[{"role": "admin_municipal", "comuna_id": 1, "empresa_id": None}],
        )
    )

    verificador = SupabaseVerificadorSesion(
        base_url=BASE_URL,
        anon_key=ANON_KEY,
        service_role_key=SERVICE_KEY,
        ttl_s=60.0,
        reloj=lambda: ahora[0],
    )

    primero = verificador.usuario(token)
    assert primero is not None
    assert auth_route.call_count == 1
    assert profile_route.call_count == 1

    # Clave interna es sha256 y no contiene el token crudo
    claves = list(verificador._cache.keys())
    assert claves == [hashlib.sha256(token.encode("utf-8")).hexdigest()]
    assert all(token not in clave for clave in claves)

    # Segunda llamada dentro del TTL no hace HTTP
    ahora[0] = 159.0
    segundo = verificador.usuario(token)
    assert segundo == primero
    assert auth_route.call_count == 1
    assert profile_route.call_count == 1

    # Al cumplirse el TTL vuelve a consultar
    ahora[0] = 160.0
    tercero = verificador.usuario(token)
    assert tercero == primero
    assert auth_route.call_count == 2
    assert profile_route.call_count == 2


@respx.mock
def test_cache_tambien_guarda_resultados_none() -> None:
    ahora = [10.0]
    auth_route = respx.get(f"{BASE_URL}/auth/v1/user").mock(return_value=httpx.Response(401))

    verificador = SupabaseVerificadorSesion(
        base_url=BASE_URL,
        anon_key=ANON_KEY,
        service_role_key=SERVICE_KEY,
        ttl_s=30.0,
        reloj=lambda: ahora[0],
    )

    assert verificador.usuario("jwt-invalido") is None
    assert verificador.usuario("jwt-invalido") is None
    assert auth_route.call_count == 1

    ahora[0] = 41.0
    assert verificador.usuario("jwt-invalido") is None
    assert auth_route.call_count == 2


@respx.mock
def test_cache_descarta_entradas_mas_viejas_al_superar_256() -> None:
    auth_route = respx.get(f"{BASE_URL}/auth/v1/user").mock(return_value=httpx.Response(401))
    verificador = SupabaseVerificadorSesion(
        base_url=BASE_URL,
        anon_key=ANON_KEY,
        service_role_key=SERVICE_KEY,
        ttl_s=60.0,
        reloj=lambda: 0.0,
    )

    for i in range(260):
        assert verificador.usuario(f"tok-{i}") is None

    assert len(verificador._cache) == 256
    assert auth_route.call_count == 260

    # Los más nuevos siguen cacheados
    assert verificador.usuario("tok-259") is None
    assert auth_route.call_count == 260

    # El más viejo (tok-0) fue descartado y vuelve a consultar HTTP
    clave_vieja = hashlib.sha256(b"tok-0").hexdigest()
    assert clave_vieja not in verificador._cache
    assert verificador.usuario("tok-0") is None
    assert auth_route.call_count == 261


# ---------------------------------------------------------------------------
# autorizar(): ramas a), b) y c)
# ---------------------------------------------------------------------------


def test_autorizar_tool_secret_valido_y_fallido(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "tool_secret", "secreto-voz")
    verificador = FakeVerificador({"tok-admin": _admin_usuario()})

    # Coincide → None (llamada de servicio) y no consulta verificador
    assert (
        autorizar(
            ["admin_municipal"],
            authorization=None,
            x_tool_secret="secreto-voz",
            verificador=verificador,
        )
        is None
    )
    assert verificador.tokens_consultados == []

    # No coincide → 401 incluso si viene Authorization
    with pytest.raises(HTTPException) as exc_info:
        autorizar(
            ["admin_municipal"],
            authorization="Bearer tok-admin",
            x_tool_secret="malo",
            verificador=verificador,
        )
    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == "Header X-Tool-Secret inválido."


def test_autorizar_tool_secret_cuando_no_esta_configurado(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "tool_secret", "")
    verificador = FakeVerificador()

    assert (
        autorizar(
            ["admin_municipal"],
            authorization=None,
            x_tool_secret="cualquiera",
            verificador=verificador,
        )
        is None
    )


def test_autorizar_bearer_valido_y_minusculas(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "tool_secret", "secreto-voz")
    admin = _admin_usuario()
    verificador = FakeVerificador({"tok-admin": admin})

    res_mayus = autorizar(
        ["admin_municipal"],
        authorization="Bearer tok-admin",
        x_tool_secret=None,
        verificador=verificador,
    )
    assert res_mayus == admin

    res_minus = autorizar(
        ["admin_municipal"],
        authorization="bearer tok-admin",
        x_tool_secret=None,
        verificador=verificador,
    )
    assert res_minus == admin


@pytest.mark.parametrize(
    "header_value",
    ["Basic dXNlcjpwYXNz", "Bearer", "Bearer   ", "", "Token abc", "Bearer a b"],
)
def test_autorizar_authorization_malformado_401(
    header_value: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "tool_secret", "secreto-voz")
    verificador = FakeVerificador()

    with pytest.raises(HTTPException) as exc_info:
        autorizar(
            ["admin_municipal"],
            authorization=header_value,
            x_tool_secret=None,
            verificador=verificador,
        )
    assert exc_info.value.status_code == 401


def test_autorizar_sesion_invalida_401(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "tool_secret", "secreto-voz")
    verificador = FakeVerificador({})

    with pytest.raises(HTTPException) as exc_info:
        autorizar(
            ["admin_municipal"],
            authorization="Bearer tok-invalido",
            x_tool_secret=None,
            verificador=verificador,
        )
    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == "Sesión inválida o expirada."


def test_autorizar_rol_no_permitido_403(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "tool_secret", "secreto-voz")
    verificador = FakeVerificador({"tok-jefe": _jefe_usuario()})

    with pytest.raises(HTTPException) as exc_info:
        autorizar(
            ["admin_municipal"],
            authorization="Bearer tok-jefe",
            x_tool_secret=None,
            verificador=verificador,
        )
    assert exc_info.value.status_code == 403
    assert exc_info.value.detail == "Tu rol (jefe_cuadrilla) no puede realizar esta acción."


def test_autorizar_errores_supabase_502_y_503(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "tool_secret", "secreto-voz")

    with pytest.raises(HTTPException) as exc_503:
        autorizar(
            ["admin_municipal"],
            authorization="Bearer tok",
            x_tool_secret=None,
            verificador=FakeVerificador(error=SupabaseConfigError("falta config")),
        )
    assert exc_503.value.status_code == 503

    with pytest.raises(HTTPException) as exc_502:
        autorizar(
            ["admin_municipal"],
            authorization="Bearer tok",
            x_tool_secret=None,
            verificador=FakeVerificador(error=SupabaseAPIError("timeout")),
        )
    assert exc_502.value.status_code == 502


def test_autorizar_sin_credenciales_depende_de_tool_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    verificador = FakeVerificador()

    monkeypatch.setattr(settings, "tool_secret", "secreto-voz")
    with pytest.raises(HTTPException) as exc_info:
        autorizar(
            ["admin_municipal"],
            authorization=None,
            x_tool_secret=None,
            verificador=verificador,
        )
    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == "Falta X-Tool-Secret o una sesión válida."

    monkeypatch.setattr(settings, "tool_secret", "")
    assert (
        autorizar(
            ["admin_municipal"],
            authorization=None,
            x_tool_secret=None,
            verificador=verificador,
        )
        is None
    )


# ---------------------------------------------------------------------------
# requiere() integrado con FastAPI + dependency_overrides
# ---------------------------------------------------------------------------


def test_requiere_en_app_fastapi_con_dependency_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "tool_secret", "secreto-voz")

    mini_app = FastAPI()

    @mini_app.get("/protegido")
    def endpoint_protegido(
        usuario: Usuario | None = Depends(requiere("admin_municipal")),
    ) -> dict[str, str | None]:
        return {
            "actor": usuario.email if usuario else "servicio",
            "role": usuario.role if usuario else None,
        }

    fake = FakeVerificador(
        {
            "tok-admin": _admin_usuario(),
            "tok-jefe": _jefe_usuario(),
        }
    )
    mini_app.dependency_overrides[get_verificador_sesion] = lambda: fake
    client = TestClient(mini_app)

    # 200 con Bearer admin_municipal
    r_admin = client.get("/protegido", headers={"Authorization": "Bearer tok-admin"})
    assert r_admin.status_code == 200
    assert r_admin.json() == {"actor": "admin@muni.cl", "role": "admin_municipal"}

    # 403 con Bearer jefe_cuadrilla
    r_jefe = client.get("/protegido", headers={"Authorization": "Bearer tok-jefe"})
    assert r_jefe.status_code == 403
    assert "jefe_cuadrilla" in r_jefe.json()["detail"]

    # 200 con X-Tool-Secret correcto
    r_secret = client.get("/protegido", headers={"X-Tool-Secret": "secreto-voz"})
    assert r_secret.status_code == 200
    assert r_secret.json() == {"actor": "servicio", "role": None}

    # 401 sin credenciales cuando tool_secret está configurado
    r_sin = client.get("/protegido")
    assert r_sin.status_code == 401
