"""Tests unitarios para las fotos reales de demo en supabase/seed/seed_demo_accounts.py (#66)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest

ROOT_DIR = Path(__file__).resolve().parents[2]
SEED_SCRIPT = ROOT_DIR / "supabase" / "seed" / "seed_demo_accounts.py"


def _load_seed_module():
    spec = importlib.util.spec_from_file_location("seed_demo_accounts", SEED_SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_assets_demo_existen_y_son_jpeg_validos_menores_a_500kb() -> None:
    seed = _load_seed_module()
    for _key, (filename, _obj_path) in seed.DEMO_PHOTO_ASSETS.items():
        asset = seed.ASSETS_DIR / filename
        assert asset.exists(), f"Falta asset de demo: {asset}"
        data = asset.read_bytes()
        assert data.startswith(b"\xff\xd8\xff"), f"{filename} no es JPEG válido"
        assert len(data) <= 500_000, f"{filename} supera 500 KB ({len(data)} bytes)"


def test_upload_demo_photos_usa_x_upsert_true(monkeypatch: pytest.MonkeyPatch) -> None:
    seed = _load_seed_module()
    captured: list[dict[str, Any]] = []

    class _FakeResp:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self) -> bytes:
            return b'{"Key":"fotos/antes/demo.jpg"}'

    def _fake_urlopen(req, timeout=20):
        captured.append(
            {
                "url": req.full_url,
                "method": req.get_method(),
                "headers": {k.lower(): v for k, v in req.header_items()},
                "size": len(req.data or b""),
            }
        )
        return _FakeResp()

    monkeypatch.setattr(seed.urllib.request, "urlopen", _fake_urlopen)

    urls = seed.upload_demo_photos("https://proj.supabase.co", "svc-key", bucket="fotos")

    assert urls == {
        "critico": "https://proj.supabase.co/storage/v1/object/public/fotos/antes/demo-critico.jpg",
        "bajo": "https://proj.supabase.co/storage/v1/object/public/fotos/antes/demo-bajo.jpg",
    }
    assert len(captured) == 2
    for call in captured:
        assert call["method"] == "POST"
        assert call["headers"]["x-upsert"] == "true"
        assert call["headers"]["content-type"] == "image/jpeg"
        assert call["size"] > 1000


def test_seed_sample_tickets_reemplaza_example_sin_tocar_ejemplos(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seed = _load_seed_module()
    posted_rows: list[dict[str, Any]] = []

    def _fake_api_request(base_url, service_key, method, path, payload=None, extra_headers=None):
        assert method == "POST"
        assert path == "/rest/v1/tickets"
        assert isinstance(payload, dict)
        posted_rows.append(payload)
        return 201, [{"id": len(posted_rows), **payload}]

    monkeypatch.setattr(seed, "api_request", _fake_api_request)

    photo_urls = {
        "critico": "https://proj.supabase.co/storage/v1/object/public/fotos/antes/demo-critico.jpg",
        "bajo": "https://proj.supabase.co/storage/v1/object/public/fotos/antes/demo-bajo.jpg",
    }
    seed.seed_sample_tickets("https://proj.supabase.co", "svc-key", photo_urls=photo_urls)

    assert len(posted_rows) == 2
    assert posted_rows[0]["foto_antes_url"] == photo_urls["critico"]
    assert posted_rows[1]["foto_antes_url"] == photo_urls["bajo"]
    for row in posted_rows:
        assert "example.supabase.co" not in (row.get("foto_antes_url") or "")

    # contracts/ejemplos/*.json siguen intactos con URLs de ejemplo genéricas
    critico_raw = json.loads((ROOT_DIR / "contracts" / "ejemplos" / "ticket_critico.json").read_text())
    assert "proj.supabase.co" not in critico_raw["foto_antes_url"]


def test_fix_broken_ticket_urls_parchea_solo_urls_rotas_e_idempotente(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seed = _load_seed_module()
    patches: list[tuple[str, dict[str, Any]]] = []
    db_rows = [
        {
            "id": 1,
            "riesgo": "critico",
            "foto_antes_url": "https://example.supabase.co/storage/v1/object/public/fotos/antes/42.jpg",
            "foto_despues_url": None,
        },
        {
            "id": 2,
            "riesgo": "bajo",
            "foto_antes_url": "https://example.supabase.co/storage/v1/object/public/fotos/antes/43.jpg",
            "foto_despues_url": "https://example.supabase.co/storage/v1/object/public/fotos/despues/43.jpg",
        },
        {
            "id": 3,
            "riesgo": "medio",
            "foto_antes_url": "https://proj.supabase.co/storage/v1/object/public/fotos/antes/3.jpg",
            "foto_despues_url": None,
        },
    ]

    def _fake_api_request(base_url, service_key, method, path, payload=None, extra_headers=None):
        if method == "GET":
            return 200, db_rows
        if method == "PATCH":
            assert isinstance(payload, dict)
            patches.append((path, payload))
            tid = int(path.split("id=eq.")[1])
            for row in db_rows:
                if row["id"] == tid:
                    row.update(payload)
            return 200, []
        raise AssertionError(f"Método inesperado: {method}")

    monkeypatch.setattr(seed, "api_request", _fake_api_request)
    photo_urls = {
        "critico": "https://proj.supabase.co/storage/v1/object/public/fotos/antes/demo-critico.jpg",
        "bajo": "https://proj.supabase.co/storage/v1/object/public/fotos/antes/demo-bajo.jpg",
    }

    updated_first = seed.fix_broken_ticket_urls(
        "https://proj.supabase.co", "svc-key", photo_urls=photo_urls
    )
    assert updated_first == 2
    assert patches == [
        ("/rest/v1/tickets?id=eq.1", {"foto_antes_url": photo_urls["critico"]}),
        (
            "/rest/v1/tickets?id=eq.2",
            {"foto_antes_url": photo_urls["bajo"], "foto_despues_url": None},
        ),
    ]

    # Segunda ejecución: idempotente, 0 actualizaciones
    updated_second = seed.fix_broken_ticket_urls(
        "https://proj.supabase.co", "svc-key", photo_urls=photo_urls
    )
    assert updated_second == 0
