import hashlib
import hmac
import json

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.main import app
from app.routers import whatsapp

SECRETO = "secreto-de-prueba"
TEL = "56912345678"


def payload(*mensajes):
    return {
        "object": "whatsapp_business_account",
        "entry": [{"id": "WABA", "changes": [{"field": "messages", "value": {
            "messaging_product": "whatsapp",
            "metadata": {"display_phone_number": "15550000000", "phone_number_id": "PNID"},
            "contacts": [{"profile": {"name": "Vecina"}, "wa_id": TEL}],
            "messages": list(mensajes),
        }}]}],
    }


def texto(body="hola"):
    return {"from": TEL, "id": "wamid.1", "timestamp": "1", "type": "text", "text": {"body": body}}


def video():
    return {"from": TEL, "id": "wamid.2", "timestamp": "1", "type": "video",
            "video": {"id": "MEDIA1", "mime_type": "video/mp4", "sha256": "x"}}


def ubicacion():
    return {"from": TEL, "id": "wamid.3", "timestamp": "1", "type": "location",
            "location": {"latitude": -38.7359, "longitude": -72.5904}}


def firmar(cuerpo: bytes, secreto=SECRETO):
    return "sha256=" + hmac.new(secreto.encode(), cuerpo, hashlib.sha256).hexdigest()


@pytest.fixture
def enviados(monkeypatch):
    lista = []
    monkeypatch.setattr(whatsapp, "enviar_whatsapp", lambda tel, msg: lista.append((tel, msg)))
    return lista


@pytest.fixture
def client(monkeypatch, enviados):
    monkeypatch.setattr(whatsapp.settings, "whatsapp_app_secret", SECRETO)
    monkeypatch.setattr(whatsapp.settings, "whatsapp_verify_token", "verifica-esto")
    return TestClient(app)


def post(client, datos, firma=None):
    cuerpo = json.dumps(datos).encode()
    return client.post("/webhook/whatsapp", content=cuerpo, headers={
        "Content-Type": "application/json",
        "X-Hub-Signature-256": firma if firma is not None else firmar(cuerpo),
    })


# --- Verificación del webhook ---

def test_verificacion_devuelve_el_challenge(client):
    r = client.get("/webhook/whatsapp", params={
        "hub.mode": "subscribe", "hub.verify_token": "verifica-esto", "hub.challenge": "1158201444"})
    assert r.status_code == 200 and r.text == "1158201444"


@pytest.mark.parametrize("token", ["otro", ""])
def test_verificacion_con_token_incorrecto_403(client, token):
    r = client.get("/webhook/whatsapp", params={
        "hub.mode": "subscribe", "hub.verify_token": token, "hub.challenge": "1"})
    assert r.status_code == 403


def test_verificacion_sin_token_configurado_403(client, monkeypatch):
    monkeypatch.setattr(whatsapp.settings, "whatsapp_verify_token", "")
    r = client.get("/webhook/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "", "hub.challenge": "1"})
    assert r.status_code == 403


# --- Mensajes entrantes ---

def test_texto_responde_bienvenida(client, enviados):
    r = post(client, payload(texto()))
    assert r.status_code == 200
    assert enviados == [("+56912345678", enviados[0][1])] and enviados[0][1].startswith("Hola")


def test_video_pide_ubicacion(client, enviados):
    post(client, payload(video()))
    assert "Video recibido" in enviados[0][1] and "Ubicación" in enviados[0][1]


def test_ubicacion(client, enviados):
    post(client, payload(ubicacion()))
    assert "-38.73590" in enviados[0][1]


def test_avisos_de_estado_no_responden(client, enviados):
    datos = payload()
    datos["entry"][0]["changes"][0]["value"] = {"statuses": [{"id": "wamid.9", "status": "delivered"}]}
    assert post(client, datos).status_code == 200
    assert enviados == []


@pytest.mark.parametrize("firma", ["", "sha256=falsa", firmar(b"otro cuerpo")])
def test_firma_invalida_403_y_no_responde(client, enviados, firma):
    assert post(client, payload(texto()), firma=firma).status_code == 403
    assert enviados == []


def test_firma_con_otro_secreto_403(client):
    cuerpo = json.dumps(payload(texto())).encode()
    assert post(client, payload(texto()), firma=firmar(cuerpo, "otro")).status_code == 403


def test_extraer_mensajes():
    ms = whatsapp.extraer_mensajes(payload(texto("hey"), video(), ubicacion()))
    assert [m.tipo for m in ms] == ["text", "video", "location"]
    assert ms[0].texto == "hey" and ms[0].telefono == "+56912345678"
    assert (ms[1].media_id, ms[1].media_tipo) == ("MEDIA1", "video/mp4")
    assert (ms[2].lat, ms[2].lng) == (-38.7359, -72.5904)
