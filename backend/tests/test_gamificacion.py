"""Tests del motor, endpoints, hooks y comandos WhatsApp de gamificación (#61)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.contrato import FilaRanking, InsigniaCodigo, Ticket, TipoEventoPuntos, VerificacionDespeje
from app.ia import pipeline
from app.ia.frames import Fotograma
from app.main import app
from app.services import cierre
from app.services.gamificacion import (
    AliasInvalido,
    EventoPuntosRegistro,
    GamificacionService,
    InsigniaOtorgada,
    VecinoRegistro,
    alias_por_defecto,
    calcular_recompensas,
    es_duplicado,
    generar_token_perfil,
    get_gamificacion_service,
    get_gamificacion_service_opcional,
    haversine_metros,
    nivel_y_avance,
    validar_alias,
)
from app.services.ingesta_whatsapp import Ingesta, MensajeEntrante
from app.services.reportes import Pendiente
from app.services.supabase_client import get_ticket_repo
from app.services.whatsapp import _ServicioWhatsApp

EJEMPLOS = Path(__file__).resolve().parents[2] / "contracts" / "ejemplos"
TEST_SECRET = "secreto-test-gamificacion"


def _cargar_ticket(archivo: str, **overrides: Any) -> Ticket:
    raw = json.loads((EJEMPLOS / archivo).read_text(encoding="utf-8"))
    raw.update(overrides)
    return Ticket.model_validate(raw)


class InMemoryGamificacionRepo:
    """Repositorio en memoria que emula las tablas, constraints UNIQUE y trigger de Postgres."""

    def __init__(self, tickets_abiertos: list[Ticket] | None = None) -> None:
        self.vecinos: dict[str, VecinoRegistro] = {}
        self.eventos: list[tuple[str, EventoPuntosRegistro]] = []
        self.insignias: dict[tuple[str, InsigniaCodigo], InsigniaOtorgada] = {}
        self.tickets_abiertos: list[Ticket] = list(tickets_abiertos or [])

    def _recalcular(self, phone: str) -> None:
        v = self.vecinos[phone]
        total = sum(e.puntos for p, e in self.eventos if p == phone)
        nivel, _, _ = nivel_y_avance(total)
        self.vecinos[phone] = VecinoRegistro(
            phone=v.phone,
            alias=v.alias,
            perfil_token=v.perfil_token,
            comuna_id=v.comuna_id,
            puntos=total,
            nivel=nivel,
            created_at=v.created_at,
        )

    def asegurar_vecino(
        self,
        phone: str,
        alias: str,
        perfil_token: str,
        comuna_id: int | None,
    ) -> VecinoRegistro:
        if phone not in self.vecinos:
            self.vecinos[phone] = VecinoRegistro(
                phone=phone,
                alias=alias,
                perfil_token=perfil_token,
                comuna_id=comuna_id,
                puntos=0,
                nivel="Vecino atento",
                created_at=datetime.now(timezone.utc),
            )
        return self.vecinos[phone]

    def obtener_vecino_por_phone(self, phone: str) -> VecinoRegistro | None:
        return self.vecinos.get(phone)

    def obtener_vecino_por_token(self, token: str) -> VecinoRegistro | None:
        for v in self.vecinos.values():
            if v.perfil_token == token:
                return v
        return None

    def actualizar_alias(self, phone: str, alias: str) -> VecinoRegistro:
        v = self.vecinos[phone]
        actualizado = VecinoRegistro(
            phone=v.phone,
            alias=alias,
            perfil_token=v.perfil_token,
            comuna_id=v.comuna_id,
            puntos=v.puntos,
            nivel=v.nivel,
            created_at=v.created_at,
        )
        self.vecinos[phone] = actualizado
        return actualizado

    def contar_reportes_premiados_hoy(self, phone: str, desde_utc: datetime) -> int:
        return len(
            {
                e.ticket_id
                for p, e in self.eventos
                if p == phone
                and e.tipo in ("reporte_aceptado", "co_reporte")
                and e.created_at >= desde_utc
            }
        )

    def listar_tickets_abiertos_recientes(self, desde_utc: datetime) -> list[Ticket]:
        return [t for t in self.tickets_abiertos if t.created_at >= desde_utc]

    def contar_podas_cerradas(self, phone: str) -> int:
        return sum(1 for p, e in self.eventos if p == phone and e.tipo == "poda_verificada")

    def listar_insignias_vecino(self, phone: str) -> list[InsigniaOtorgada]:
        return [ins for (p, _), ins in self.insignias.items() if p == phone]

    def insertar_eventos(
        self,
        phone: str,
        ticket_id: int,
        eventos: Sequence[tuple[TipoEventoPuntos, int]],
    ) -> list[EventoPuntosRegistro]:
        existentes = {(p, e.ticket_id, e.tipo) for p, e in self.eventos}
        nuevos: list[EventoPuntosRegistro] = []
        ahora = datetime.now(timezone.utc)
        for tipo, puntos in eventos:
            clave = (phone, ticket_id, tipo)
            if clave in existentes:
                continue
            existentes.add(clave)
            reg = EventoPuntosRegistro(
                ticket_id=ticket_id,
                tipo=tipo,
                puntos=puntos,
                created_at=ahora,
            )
            self.eventos.append((phone, reg))
            nuevos.append(reg)
        if nuevos:
            self._recalcular(phone)
        return nuevos

    def insertar_insignias(
        self,
        phone: str,
        ticket_id: int,
        insignias: Sequence[tuple[InsigniaCodigo, str | None]],
    ) -> list[InsigniaOtorgada]:
        nuevas: list[InsigniaOtorgada] = []
        for codigo, detalle in insignias:
            clave = (phone, codigo)
            if clave in self.insignias:
                continue
            ins = InsigniaOtorgada(codigo=codigo, detalle=detalle, ticket_id=ticket_id)
            self.insignias[clave] = ins
            nuevas.append(ins)
        return nuevas

    def listar_eventos_vecino(self, phone: str, limite: int = 20) -> list[EventoPuntosRegistro]:
        propios = [e for p, e in self.eventos if p == phone]
        return list(reversed(propios))[:limite]

    def sumar_puntos_ticket(self, ticket_id: int) -> int:
        return sum(e.puntos for _, e in self.eventos if e.ticket_id == ticket_id)

    def obtener_ranking(self, comuna_id: int | None = None, limite: int = 10) -> list[FilaRanking]:
        candidatos = [
            v
            for v in self.vecinos.values()
            if v.puntos > 0 and (comuna_id is None or v.comuna_id == comuna_id)
        ]
        candidatos.sort(key=lambda v: (-v.puntos, v.created_at))
        return [
            FilaRanking(posicion=idx, alias=v.alias, nivel=v.nivel, puntos=v.puntos)
            for idx, v in enumerate(candidatos[:limite], start=1)
        ]


# --- 1. Reglas puras --------------------------------------------------------


def test_reglas_analizado_bajo_medio_critico_y_previsor():
    bajo = _cargar_ticket("ticket_bajo.json")
    c_bajo = calcular_recompensas(bajo, "analizado")
    assert c_bajo.eventos == (("reporte_aceptado", 10),)
    assert c_bajo.puntos_totales == 10
    assert [cod for cod, _ in c_bajo.insignias] == ["primer_reporte"]

    medio = _cargar_ticket("ticket_bajo.json", riesgo="medio")
    c_medio = calcular_recompensas(medio, "analizado", insignias_existentes={"primer_reporte"})
    assert c_medio.eventos == (("reporte_aceptado", 10), ("bono_riesgo_medio", 5))
    assert c_medio.puntos_totales == 15
    assert c_medio.insignias == ()

    critico = _cargar_ticket("ticket_critico.json")  # rafaga_max_kmh = 68.x (> 50)
    c_crit = calcular_recompensas(critico, "analizado")
    assert c_crit.eventos == (("reporte_aceptado", 10), ("bono_riesgo_critico", 15))
    assert c_crit.puntos_totales == 25
    insignias_dict = dict(c_crit.insignias)
    assert set(insignias_dict) == {"primer_reporte", "primer_reporte_critico", "previsor"}
    assert insignias_dict["previsor"] == f"Ráfaga de {round(critico.clima.rafaga_max_kmh)} km/h"  # type: ignore[union-attr]


def test_reglas_descartado_y_cierre_con_insignia_podas():
    desc = _cargar_ticket("ticket_descartado.json")
    c_desc = calcular_recompensas(desc, "descartado")
    assert c_desc.eventos == ()
    assert c_desc.insignias == ()

    t = _cargar_ticket("ticket_critico.json", estado="cerrado")
    c2 = calcular_recompensas(t, "cerrado", podas_previas=1)
    assert c2.eventos == (("poda_verificada", 20),)
    assert c2.insignias == ()

    c3 = calcular_recompensas(t, "cerrado", podas_previas=2)
    assert c3.eventos == (("poda_verificada", 20),)
    assert c3.insignias == (("podas_logradas", "3 de 3 podas"),)


def test_reglas_co_reporte_y_limite_diario():
    critico = _cargar_ticket("ticket_critico.json")
    c_dup = calcular_recompensas(critico, "analizado", es_co_reporte=True)
    assert c_dup.eventos == (("co_reporte", 3),)
    assert c_dup.puntos_totales == 3
    assert c_dup.es_co_reporte is True
    # Co-reporte no da bono crítico ni insignia crítica/previsor
    assert [cod for cod, _ in c_dup.insignias] == ["primer_reporte"]

    c_lim = calcular_recompensas(critico, "analizado", reportes_premiados_hoy=5)
    assert c_lim.eventos == ()
    assert c_lim.insignias == ()
    assert c_lim.limite_diario_alcanzado is True


def test_deteccion_duplicado_haversine_y_ventana():
    ahora = datetime(2026, 12, 6, 15, 0, tzinfo=timezone.utc)
    base = _cargar_ticket("ticket_critico.json", id=10, lat=-38.7359, lng=-72.5904, created_at=ahora - timedelta(days=2))
    # ~11 m al norte (< 30 m) y 2 días después (< 7 días)
    cercano = _cargar_ticket("ticket_critico.json", id=11, lat=-38.7358, lng=-72.5904, created_at=ahora)
    assert haversine_metros(base.lat, base.lng, cercano.lat, cercano.lng) < 30.0
    assert es_duplicado(cercano, [base, cercano], ahora=ahora) is True

    # > 30 m (~111 m)
    lejano = _cargar_ticket("ticket_critico.json", id=12, lat=-38.7349, lng=-72.5904, created_at=ahora)
    assert haversine_metros(base.lat, base.lng, lejano.lat, lejano.lng) > 30.0
    assert es_duplicado(lejano, [base], ahora=ahora) is False

    # Ticket antiguo (>= 7 días)
    viejo = _cargar_ticket("ticket_critico.json", id=9, lat=-38.7359, lng=-72.5904, created_at=ahora - timedelta(days=8))
    assert es_duplicado(cercano, [viejo], ahora=ahora) is False

    # Ticket ya cerrado no cuenta como duplicado abierto
    cerrado = _cargar_ticket("ticket_critico.json", id=8, estado="cerrado", lat=-38.7359, lng=-72.5904, created_at=ahora - timedelta(days=1))
    assert es_duplicado(cercano, [cerrado], ahora=ahora) is False


@pytest.mark.parametrize(
    "puntos, esperado",
    [
        (0, ("Vecino atento", "Vigía del barrio", 50)),
        (49, ("Vecino atento", "Vigía del barrio", 1)),
        (50, ("Vigía del barrio", "Guardián de la red", 100)),
        (150, ("Guardián de la red", "GuardaRed de oro", 250)),
        (400, ("GuardaRed de oro", None, 0)),
        (900, ("GuardaRed de oro", None, 0)),
    ],
)
def test_nivel_y_avance(puntos: int, esperado: tuple[str, str | None, int]):
    assert nivel_y_avance(puntos) == esperado


def test_token_alias_y_privacidad():
    phone = "+56987654321"
    tok1 = generar_token_perfil(phone, secret=TEST_SECRET)
    tok2 = generar_token_perfil(phone, secret=TEST_SECRET)
    tok_otro_sec = generar_token_perfil(phone, secret="otro-secreto")
    assert tok1 == tok2
    assert tok1 != tok_otro_sec
    assert len(tok1) == 24
    assert "87654321" not in tok1 and "4321" not in tok1

    alias = alias_por_defecto(phone, secret=TEST_SECRET)
    assert alias.startswith("Vecino ")
    assert len(alias) == len("Vecino XXXX")
    assert "4321" not in alias

    assert validar_alias("  Vecina   Sol  ") == "Vecina Sol"
    assert validar_alias("Doña Inés-2") == "Doña Inés-2"
    for invalido in ["a", "x" * 31, "+56987654321", "987654321", "soy admin", "hola weon", "drop;table"]:
        with pytest.raises(AliasInvalido):
            validar_alias(invalido)


# --- 2. Servicio + idempotencia + límite diario -----------------------------


def test_servicio_idempotente_y_ciclo_completo():
    ahora = datetime.now(timezone.utc)
    repo = InMemoryGamificacionRepo()
    svc = GamificacionService(repo, secret=TEST_SECRET, app_base_url="https://guardared.cl", ahora=ahora)

    ticket = _cargar_ticket("ticket_critico.json", id=42, created_at=ahora)
    r1 = svc.registrar(ticket, "analizado")
    assert r1.puntos_ganados == 25
    assert r1.total_puntos == 25
    assert r1.nivel == "Vecino atento"
    assert set(r1.insignias_nuevas) == {"primer_reporte", "primer_reporte_critico", "previsor"}

    # Reintento idempotente: no suma dos veces ni repite insignias
    r1_dup = svc.registrar(ticket, "analizado")
    assert r1_dup.puntos_ganados == 0
    assert r1_dup.total_puntos == 25
    assert r1_dup.insignias_nuevas == ()

    # Cierre del mismo ticket (+20 pts)
    r2 = svc.registrar(ticket, "cerrado")
    assert r2.puntos_ganados == 20
    assert r2.total_puntos == 45
    assert svc.puntos_ticket(42) == 45

    # Reintento de cierre también es idempotente
    r2_dup = svc.registrar(ticket, "cerrado")
    assert r2_dup.puntos_ganados == 0
    assert r2_dup.total_puntos == 45


def test_servicio_limite_diario_cinco_reportes():
    ahora = datetime.now(timezone.utc)
    repo = InMemoryGamificacionRepo()
    svc = GamificacionService(repo, secret=TEST_SECRET, ahora=ahora)

    for i in range(1, 7):
        # Coordenadas suficientemente separadas para no ser co-reporte
        t = _cargar_ticket(
            "ticket_bajo.json",
            id=100 + i,
            lat=-38.73 + i * 0.01,
            lng=-72.59,
            created_at=ahora,
        )
        res = svc.registrar(t, "analizado")
        if i <= 5:
            assert res.puntos_ganados == 10
            assert res.limite_diario_alcanzado is False
        else:
            assert res.puntos_ganados == 0
            assert res.limite_diario_alcanzado is True

    assert repo.obtener_vecino_por_phone("+56987654321").puntos == 50  # type: ignore[union-attr]


# --- 3. Endpoints REST (/api/vecinos/* y /api/tickets/{id}/publico) ---------


def test_endpoints_ranking_perfil_y_ticket_publico():
    ahora = datetime.now(timezone.utc)
    repo = InMemoryGamificacionRepo()
    svc = GamificacionService(repo, secret=TEST_SECRET, app_base_url="https://guardared.cl", ahora=ahora)

    t1 = _cargar_ticket("ticket_critico.json", id=42, reporter_phone="+56911112222", comuna_id=1, created_at=ahora)
    t2 = _cargar_ticket("ticket_bajo.json", id=43, reporter_phone="+56933334444", comuna_id=1, lat=-38.70, created_at=ahora)
    t3 = _cargar_ticket("ticket_bajo.json", id=44, reporter_phone="+56955556666", comuna_id=2, lat=-38.60, created_at=ahora)
    svc.registrar(t1, "analizado")  # 25 pts
    svc.registrar(t2, "analizado")  # 10 pts
    svc.registrar(t3, "analizado")  # 10 pts (comuna 2)

    class SimpleTicketRepo:
        def get_ticket(self, ticket_id: int) -> Ticket | None:
            return {42: t1, 43: t2}.get(ticket_id)

    app.dependency_overrides[get_gamificacion_service] = lambda: svc
    app.dependency_overrides[get_gamificacion_service_opcional] = lambda: svc
    app.dependency_overrides[get_ticket_repo] = lambda: SimpleTicketRepo()
    try:
        client = TestClient(app)

        # Ranking filtrado por comuna_id=1
        r_rank = client.get("/api/vecinos/ranking?comuna_id=1")
        assert r_rank.status_code == 200
        filas = r_rank.json()
        assert len(filas) == 2
        assert [f["puntos"] for f in filas] == [25, 10]
        assert [f["posicion"] for f in filas] == [1, 2]
        assert "+569" not in r_rank.text

        # Perfil por token firmado
        token = generar_token_perfil("+56911112222", secret=TEST_SECRET)
        r_perf = client.get(f"/api/vecinos/perfil/{token}")
        assert r_perf.status_code == 200
        perfil = r_perf.json()
        assert perfil["puntos"] == 25
        assert perfil["nivel"] == "Vecino atento"
        assert perfil["siguiente_nivel"] == "Vigía del barrio"
        assert perfil["puntos_para_siguiente"] == 25
        assert len(perfil["insignias"]) == 4
        assert len(perfil["historial"]) == 2
        assert "+56911112222" not in r_perf.text

        # Token inexistente -> 404
        assert client.get("/api/vecinos/perfil/token-que-no-existe").status_code == 404

        # Ticket público incluye puntos_otorgados
        r_pub = client.get("/api/tickets/42/publico")
        assert r_pub.status_code == 200
        assert r_pub.json()["puntos_otorgados"] == 25
    finally:
        app.dependency_overrides.clear()


# --- 4. Hooks (pipeline + cierre) y comandos WhatsApp (PUNTOS / ALIAS) ------


class FakeWhatsApp(_ServicioWhatsApp):
    def __init__(self) -> None:
        self.app_base_url = "https://guardared.cl"
        self.default_cuadrilla_phone = "+56999990000"
        self.enviados: list[tuple[str, str]] = []

    def enviar_mensaje(self, to_phone: str, body: str) -> dict[str, Any]:
        self.enviados.append((to_phone, body))
        return {"sent": True}


def test_pipeline_y_cierre_anexan_puntos_al_whatsapp(monkeypatch: pytest.MonkeyPatch):
    ahora = datetime.now(timezone.utc)
    critico = _cargar_ticket("ticket_critico.json", id=42, created_at=ahora)
    repo_gam = InMemoryGamificacionRepo()
    svc_gam = GamificacionService(repo_gam, secret=TEST_SECRET, app_base_url="https://guardared.cl", ahora=ahora)
    wa = FakeWhatsApp()

    # 1) Hook en pipeline.procesar_ticket
    fotos = [Fotograma(segundo=2 * i, nitidez=1.0, jpeg=b"foto") for i in range(3)]
    monkeypatch.setattr(pipeline, "mejores_fotogramas", lambda _: fotos)
    monkeypatch.setattr(pipeline, "analizar_fotogramas", lambda f, http=None: critico.analisis)
    monkeypatch.setattr(pipeline, "obtener_clima", lambda lat, lng, http=None: critico.clima)

    class SbFake:
        @property
        def storage(self):
            return self

        def from_(self, _):
            return self

        def upload(self, *a, **k):
            return None

        def get_public_url(self, ruta):
            return f"https://x.supabase.co/storage/v1/object/public/fotos/{ruta}"

        def table(self, _):
            return self

        def update(self, campos):
            self._campos = campos
            return self

        def eq(self, *_):
            return self

        def execute(self):
            fila = {**critico.model_dump(mode="json"), **self._campos}
            return type("Resp", (), {"data": [fila]})()

    pipeline.procesar_ticket(SbFake(), 42, "x.mp4", critico.lat, critico.lng, whatsapp=wa, gamificacion=svc_gam)
    assert len(wa.enviados) == 1
    assert "+25 pts" in wa.enviados[0][1]
    assert "/vecino/" in wa.enviados[0][1]

    # 2) Hook en cierre.verificar_y_cerrar
    despachado = _cargar_ticket(
        "ticket_critico.json",
        id=42,
        estado="despachado",
        foto_despues_url="https://x.supabase.co/storage/v1/object/public/fotos/despues/42.jpg",
        created_at=ahora,
    )

    class RepoCierre:
        def get_ticket(self, _id: int) -> Ticket:
            return despachado

        def update_ticket(self, _id: int, fields: dict[str, Any], expected_estado=None) -> Ticket:
            return Ticket.model_validate({**despachado.model_dump(), **fields})

        def upload_foto_despues(self, *a, **k) -> str:
            return ""

        def upload_oficio(self, *a, **k) -> str:
            return ""

    cierre.verificar_y_cerrar(
        42,
        repo=RepoCierre(),
        whatsapp=wa,
        verificar=lambda *_: VerificacionDespeje(despejado=True, confianza=0.95, descripcion="Despejado"),
        descargar=lambda _: b"img",
        emitir=lambda *a, **k: None,
        gamificacion=svc_gam,
    )
    assert len(wa.enviados) == 2
    assert "+20 pts" in wa.enviados[1][1]
    assert svc_gam.puntos_ticket(42) == 45


def test_comandos_whatsapp_puntos_y_alias_no_rompen_pendiente():
    ahora = datetime.now(timezone.utc)
    repo_gam = InMemoryGamificacionRepo()
    svc_gam = GamificacionService(repo_gam, secret=TEST_SECRET, app_base_url="https://guardared.cl", ahora=ahora)

    pendiente_guardado = Pendiente(
        phone="+56911112222",
        video_url="wa-media:vid123",
        lat=None,
        lng=None,
        direccion=None,
        expires_at=ahora + timedelta(minutes=5),
    )

    class RepoPendientesFake:
        def __init__(self) -> None:
            self.borrado = False

        def obtener(self, phone: str) -> Pendiente | None:
            return pendiente_guardado

        def guardar(self, phone: str, campos: dict[str, Any]) -> Pendiente:
            raise AssertionError("PUNTOS/ALIAS no deben modificar reportes_pendientes")

        def borrar(self, phone: str) -> None:
            self.borrado = True

        def crear_ticket(self, campos: dict[str, Any]) -> Ticket:
            raise AssertionError("PUNTOS/ALIAS no deben crear tickets")

    respuestas: list[tuple[str, str]] = []
    repo_pend = RepoPendientesFake()
    ingesta = Ingesta(
        repo_pend,
        lambda tel, msg: respuestas.append((tel, msg)),
        gamificacion=svc_gam,
    )

    # Comando PUNTOS
    ingesta.manejar(MensajeEntrante(id="m1", telefono="+56911112222", tipo="text", texto="PUNTOS"))
    assert len(respuestas) == 1
    assert "Puntos: 0 pts" in respuestas[0][1]
    assert "https://guardared.cl/vecino/" in respuestas[0][1]
    assert repo_pend.borrado is False

    # Comando ALIAS sin nombre -> ayuda
    ingesta.manejar(MensajeEntrante(id="m2", telefono="+56911112222", tipo="text", texto="ALIAS"))
    assert "ALIAS Vecina Sol" in respuestas[1][1]

    # Comando ALIAS válido
    ingesta.manejar(MensajeEntrante(id="m3", telefono="+56911112222", tipo="text", texto="alias Vecina Sol"))
    assert "Vecina Sol" in respuestas[2][1]
    assert repo_gam.obtener_vecino_por_phone("+56911112222").alias == "Vecina Sol"  # type: ignore[union-attr]

    # Comando ALIAS prohibido
    ingesta.manejar(MensajeEntrante(id="m4", telefono="+56911112222", tipo="text", texto="ALIAS 912345678"))
    assert "No pudimos cambiar tu alias" in respuestas[3][1]
    assert repo_gam.obtener_vecino_por_phone("+56911112222").alias == "Vecina Sol"  # type: ignore[union-attr]


def test_migracion_005_incluye_tablas_trigger_vista_y_rls():
    sql = (
        Path(__file__).resolve().parents[2]
        / "supabase"
        / "migrations"
        / "005_gamificacion.sql"
    ).read_text(encoding="utf-8")
    for esperado in (
        "create table if not exists public.vecinos",
        "create table if not exists public.eventos_puntos",
        "unique (phone, ticket_id, tipo)",
        "create table if not exists public.insignias",
        "create table if not exists public.vecino_insignias",
        "create trigger trg_eventos_puntos_recalcular",
        "create or replace view public.ranking_comunal",
        "alter table public.vecinos enable row level security",
        "alter table public.eventos_puntos enable row level security",
        "revoke all on table public.vecinos from anon, authenticated",
    ):
        assert esperado in sql

