import json
from pathlib import Path

import pytest

from app.contrato import AnalisisVision, Clima, Ticket
from app.ia import pipeline
from app.ia.clima import ErrorClima
from app.ia.frames import Fotograma
from app.ia.vision import ErrorConfiguracion, ErrorServicioIA, ErrorVision

EJEMPLOS = Path(__file__).resolve().parents[2] / "contracts" / "ejemplos"
CRITICO = json.loads((EJEMPLOS / "ticket_critico.json").read_text())
FOTOS = [Fotograma(segundo=2 * i, nitidez=1.0, jpeg=b"foto%d" % i) for i in range(3)]


class SupabaseFalso:
    """Registra las llamadas que hace guardar_resultado."""

    def __init__(self):
        self.subidas, self.updates, self.filtros = [], [], []

    # storage.from_(bucket).upload / get_public_url
    @property
    def storage(self):
        return self

    def from_(self, bucket):
        self.bucket = bucket
        return self

    def upload(self, ruta, datos, opciones):
        self.subidas.append((ruta, datos, opciones))

    def get_public_url(self, ruta):
        return f"https://x.supabase.co/storage/v1/object/public/{self.bucket}/{ruta}"

    # table("tickets").update(...).eq(...).eq(...).execute()
    def table(self, nombre):
        self.tabla = nombre
        return self

    def update(self, campos):
        self.updates.append(campos)
        return self

    def eq(self, col, val):
        self.filtros.append((col, val))
        return self

    def execute(self):
        return None


@pytest.fixture
def ia_critica(monkeypatch):
    monkeypatch.setattr(pipeline, "analizar_fotogramas", lambda f, http=None: AnalisisVision(**CRITICO["analisis"]))
    monkeypatch.setattr(pipeline, "obtener_clima", lambda lat, lng, http=None: Clima(**CRITICO["clima"]))


def test_video_critico_reproduce_el_ejemplo_del_contrato(ia_critica):
    r = pipeline.analizar_video("x.mp4", CRITICO["lat"], CRITICO["lng"], fotogramas=FOTOS)
    assert r.estado == "analizado"
    assert r.riesgo_detalle.model_dump() == CRITICO["riesgo_detalle"]
    assert r.jurisdiccion == "electrica"
    assert r.foto_antes_jpeg == b"foto1"  # fotograma_principal = 1


def test_guardar_actualiza_ticket_y_sube_foto(ia_critica):
    sb = SupabaseFalso()
    r = pipeline.analizar_video("x.mp4", 0, 0, fotogramas=FOTOS)
    campos = pipeline.guardar_resultado(sb, 42, r)

    assert sb.subidas == [("antes/42.jpg", b"foto1", {"content-type": "image/jpeg", "upsert": "true"})]
    assert sb.tabla == "tickets"
    assert sb.filtros == [("id", 42), ("estado", "recibido")]
    assert campos["riesgo"] == "critico"
    assert campos["foto_antes_url"].endswith(f"/{pipeline.settings.supabase_storage_bucket}/antes/42.jpg")

    # La fila resultante cumple el contrato Ticket
    fila = {**CRITICO, **campos}
    Ticket.model_validate(fila)


def test_escena_invalida_se_descarta_sin_consultar_clima(monkeypatch):
    invalida = AnalisisVision(escena_valida=False, contacto="despejado", tipo_linea="desconocida", follaje="ralo",
                              confianza=0, descripcion="Video muy oscuro", fotograma_principal=0)
    monkeypatch.setattr(pipeline, "analizar_fotogramas", lambda f, http=None: invalida)
    monkeypatch.setattr(pipeline, "obtener_clima", lambda *a, **k: pytest.fail("no debe consultar clima"))
    r = pipeline.analizar_video("x.mp4", 0, 0, fotogramas=FOTOS)
    assert (r.estado, r.motivo, r.riesgo_detalle) == ("descartado", "Video muy oscuro", None)

    sb = SupabaseFalso()
    campos = pipeline.guardar_resultado(sb, 7, r)
    assert sb.subidas == [] and campos["estado"] == "descartado" and campos["riesgo"] is None


def test_falla_de_ia_descarta(monkeypatch):
    def falla(*a, **k):
        raise ErrorVision("timeout")

    monkeypatch.setattr(pipeline, "analizar_fotogramas", falla)
    r = pipeline.analizar_video("x.mp4", 0, 0, fotogramas=FOTOS)
    assert r.estado == "descartado" and r.analisis is None and r.motivo


def test_falla_de_clima_deja_el_ticket_en_recibido(monkeypatch):
    monkeypatch.setattr(pipeline, "analizar_fotogramas", lambda f, http=None: AnalisisVision(**CRITICO["analisis"]))

    def falla(*a, **k):
        raise ErrorClima("Open-Meteo caído")

    monkeypatch.setattr(pipeline, "obtener_clima", falla)
    monkeypatch.setattr(pipeline, "mejores_fotogramas", lambda video: FOTOS)
    sb = SupabaseFalso()
    with pytest.raises(ErrorClima):
        pipeline.procesar_ticket(sb, 1, "x.mp4", 0, 0)
    assert sb.updates == [] and sb.subidas == []


@pytest.mark.parametrize("error", [ErrorConfiguracion("Mistral HTTP 402: sin saldo"), ErrorServicioIA("Mistral HTTP 503")])
def test_fallas_nuestras_no_descartan_el_ticket(monkeypatch, error):
    def falla(*a, **k):
        raise error

    monkeypatch.setattr(pipeline, "analizar_fotogramas", falla)
    monkeypatch.setattr(pipeline, "mejores_fotogramas", lambda video: FOTOS)
    sb = SupabaseFalso()
    with pytest.raises(type(error)):
        pipeline.procesar_ticket(sb, 1, "x.mp4", 0, 0)
    assert sb.updates == []  # sigue en 'recibido'; el vecino no recibe "graba de nuevo"
