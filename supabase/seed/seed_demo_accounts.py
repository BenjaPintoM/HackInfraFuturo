#!/usr/bin/env python3
"""Seed de cuentas demo para GuardaRed en Supabase.

Crea (de forma idempotente) las 3 cuentas institucionales en auth.users y sus
filas correspondientes en public.profiles:
  - admin_municipal (comuna_id = 1)
  - jefe_cuadrilla  (comuna_id = 1, empresa_id = 1)
  - operario_poda   (comuna_id = 1, empresa_id = 1)

Opcionalmente:
  - `--with-sample-tickets`: sube las fotos de demo al bucket público `fotos` e
    inserta tickets de ejemplo desde `contracts/ejemplos/` usando URLs reales.
  - `--fix-broken-urls`: sube las fotos de demo (idempotente) y reemplaza en
    `public.tickets` cualquier URL ficticia (`example.supabase.co`) por la URL
    real en Supabase Storage.

  - `--with-gamification`: inserta (de forma idempotente) vecinos de ejemplo en
    `public.vecinos` para poblar el ranking de la homepage en la demo (#61).

Uso:
  python3 supabase/seed/seed_demo_accounts.py
  python3 supabase/seed/seed_demo_accounts.py --with-sample-tickets
  python3 supabase/seed/seed_demo_accounts.py --with-gamification
  python3 supabase/seed/seed_demo_accounts.py --fix-broken-urls

Requiere SUPABASE_URL y SUPABASE_SERVICE_ROLE_KEY en .env o variables de entorno.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
ASSETS_DIR = Path(__file__).resolve().parent / "assets"
BROKEN_DEMO_HOST = "example.supabase.co"
DEMO_PHOTO_ASSETS: dict[str, tuple[str, str]] = {
    "critico": ("rama_critico.jpg", "antes/demo-critico.jpg"),
    "bajo": ("rama_bajo.jpg", "antes/demo-bajo.jpg"),
}


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def api_request(
    base_url: str,
    service_key: str,
    method: str,
    path: str,
    payload: dict | list | None = None,
    extra_headers: dict[str, str] | None = None,
) -> tuple[int, dict | list | str]:
    url = f"{base_url.rstrip('/')}{path}"
    headers = {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
        "Content-Type": "application/json",
    }
    if extra_headers:
        headers.update(extra_headers)

    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = resp.read().decode("utf-8")
            return resp.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(body)
        except json.JSONDecodeError:
            parsed = body
        return exc.code, parsed


def find_user_id_by_email(base_url: str, service_key: str, email: str) -> str | None:
    page = 1
    while True:
        status, data = api_request(
            base_url,
            service_key,
            "GET",
            f"/auth/v1/admin/users?page={page}&per_page=100",
        )
        if status != 200 or not isinstance(data, dict):
            raise RuntimeError(f"Error listando auth.users ({status}): {data}")
        users = data.get("users", [])
        for user in users:
            if (user.get("email") or "").lower() == email.lower():
                return user["id"]
        if len(users) < 100:
            return None
        page += 1


def ensure_auth_user(base_url: str, service_key: str, email: str, role: str) -> str:
    existing_id = find_user_id_by_email(base_url, service_key, email)
    if existing_id:
        print(f"  [ok] auth.users ya existe: {email} ({existing_id})")
        return existing_id

    status, data = api_request(
        base_url,
        service_key,
        "POST",
        "/auth/v1/admin/users",
        payload={
            "email": email,
            "email_confirm": True,
            "user_metadata": {"role": role},
        },
    )
    if status not in (200, 201) or not isinstance(data, dict) or "id" not in data:
        raise RuntimeError(f"Error creando usuario {email} ({status}): {data}")

    user_id = data["id"]
    print(f"  [+] auth.users creado: {email} ({user_id})")
    return user_id


def upsert_profile(base_url: str, service_key: str, profile: dict) -> None:
    status, data = api_request(
        base_url,
        service_key,
        "POST",
        "/rest/v1/profiles?on_conflict=id",
        payload=profile,
        extra_headers={"Prefer": "resolution=merge-duplicates,return=representation"},
    )
    if status not in (200, 201):
        raise RuntimeError(f"Error haciendo upsert en profiles ({status}): {data}")
    print(
        f"  [ok] profile actualizado: role={profile['role']}, "
        f"comuna_id={profile['comuna_id']}, empresa_id={profile['empresa_id']}"
    )


def build_public_storage_url(base_url: str, bucket: str, object_path: str) -> str:
    clean_path = object_path.lstrip("/")
    return f"{base_url.rstrip('/')}/storage/v1/object/public/{bucket}/{clean_path}"


def is_broken_demo_url(url: object) -> bool:
    return isinstance(url, str) and BROKEN_DEMO_HOST in url


def upload_storage_object(
    base_url: str,
    service_key: str,
    bucket: str,
    object_path: str,
    data: bytes,
    content_type: str = "image/jpeg",
) -> str:
    clean_path = object_path.lstrip("/")
    url = f"{base_url.rstrip('/')}/storage/v1/object/{bucket}/{clean_path}"
    headers = {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
        "Content-Type": content_type,
        "x-upsert": "true",
    }
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            status = resp.status
            body = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"Error subiendo {bucket}/{clean_path} ({exc.code}): {body}"
        ) from exc

    if status not in (200, 201):
        raise RuntimeError(f"Error subiendo {bucket}/{clean_path} ({status}): {body}")
    return build_public_storage_url(base_url, bucket, clean_path)


def upload_demo_photos(
    base_url: str,
    service_key: str,
    bucket: str = "fotos",
    assets_dir: Path = ASSETS_DIR,
) -> dict[str, str]:
    """Sube las fotos reales de demo al bucket público de forma idempotente."""
    urls: dict[str, str] = {}
    print(f"\nSubiendo fotos reales de demo al bucket '{bucket}'...")
    for key, (filename, object_path) in DEMO_PHOTO_ASSETS.items():
        asset_path = assets_dir / filename
        if not asset_path.exists():
            raise FileNotFoundError(f"No se encontró la foto de demo: {asset_path}")
        public_url = upload_storage_object(
            base_url,
            service_key,
            bucket=bucket,
            object_path=object_path,
            data=asset_path.read_bytes(),
            content_type="image/jpeg",
        )
        urls[key] = public_url
        print(f"  [ok] {filename} -> {public_url}")
    return urls


def resolve_demo_photo_url(riesgo: str | None, photo_urls: dict[str, str]) -> str:
    if riesgo == "critico" and "critico" in photo_urls:
        return photo_urls["critico"]
    if "bajo" in photo_urls:
        return photo_urls["bajo"]
    return next(iter(photo_urls.values()))


def seed_sample_tickets(
    base_url: str,
    service_key: str,
    bucket: str = "fotos",
    photo_urls: dict[str, str] | None = None,
) -> None:
    if photo_urls is None:
        photo_urls = upload_demo_photos(base_url, service_key, bucket=bucket)

    ejemplos_dir = ROOT_DIR / "contracts" / "ejemplos"
    sample_files = ["ticket_critico.json", "ticket_bajo.json"]
    print("\nInsertando tickets de ejemplo en public.tickets...")
    for filename in sample_files:
        file_path = ejemplos_dir / filename
        if not file_path.exists():
            print(f"  [skip] no encontrado: {file_path}")
            continue
        raw = json.loads(file_path.read_text(encoding="utf-8"))
        # Quitar id, created_at y updated_at para que Postgres los genere
        row = {
            k: v
            for k, v in raw.items()
            if k not in ("id", "created_at", "updated_at")
        }
        if is_broken_demo_url(row.get("foto_antes_url")):
            row["foto_antes_url"] = resolve_demo_photo_url(row.get("riesgo"), photo_urls)
        if is_broken_demo_url(row.get("foto_despues_url")):
            row["foto_despues_url"] = None

        status, data = api_request(
            base_url,
            service_key,
            "POST",
            "/rest/v1/tickets",
            payload=row,
            extra_headers={"Prefer": "return=representation"},
        )
        if status not in (200, 201):
            raise RuntimeError(f"Error insertando {filename} ({status}): {data}")
        inserted = data[0] if isinstance(data, list) and data else data
        print(
            f"  [+] ticket #{inserted.get('id')} ({filename}): "
            f"estado={inserted.get('estado')}, riesgo={inserted.get('riesgo')}"
        )


def fix_broken_ticket_urls(
    base_url: str,
    service_key: str,
    bucket: str = "fotos",
    photo_urls: dict[str, str] | None = None,
) -> int:
    """Reemplaza URLs de example.supabase.co en public.tickets por fotos reales en Storage."""
    if photo_urls is None:
        photo_urls = upload_demo_photos(base_url, service_key, bucket=bucket)

    print("\nBuscando tickets con URLs ficticias (example.supabase.co)...")
    status, rows = api_request(
        base_url,
        service_key,
        "GET",
        "/rest/v1/tickets?select=id,riesgo,foto_antes_url,foto_despues_url&order=id.asc",
    )
    if status != 200 or not isinstance(rows, list):
        raise RuntimeError(f"Error consultando tickets ({status}): {rows}")

    updated_count = 0
    for row in rows:
        if not isinstance(row, dict) or "id" not in row:
            continue
        patch: dict[str, str | None] = {}
        if is_broken_demo_url(row.get("foto_antes_url")):
            patch["foto_antes_url"] = resolve_demo_photo_url(row.get("riesgo"), photo_urls)
        if is_broken_demo_url(row.get("foto_despues_url")):
            patch["foto_despues_url"] = None

        if not patch:
            continue

        ticket_id = row["id"]
        patch_status, patch_data = api_request(
            base_url,
            service_key,
            "PATCH",
            f"/rest/v1/tickets?id=eq.{ticket_id}",
            payload=patch,
            extra_headers={"Prefer": "return=representation"},
        )
        if patch_status not in (200, 204):
            raise RuntimeError(
                f"Error actualizando ticket #{ticket_id} ({patch_status}): {patch_data}"
            )
        updated_count += 1
        print(f"  [ok] ticket #{ticket_id} actualizado: {', '.join(patch.keys())}")

    if updated_count == 0:
        print("  [ok] ningún ticket tiene URLs en example.supabase.co.")
    return updated_count


DEMO_GAMIFICACION_VECINOS: list[dict[str, object]] = [
    {
        "phone": "+56900000001",
        "alias": "Vecina Sol",
        "perfil_token": "seed-vecina-sol",
        "comuna_id": 1,
        "puntos": 420,
        "nivel": "GuardaRed de oro",
    },
    {
        "phone": "+56900000002",
        "alias": "Don Carlos",
        "perfil_token": "seed-don-carlos",
        "comuna_id": 1,
        "puntos": 185,
        "nivel": "Guardián de la red",
    },
    {
        "phone": "+56900000003",
        "alias": "Vecino 7K2P",
        "perfil_token": "seed-vecino-7k2p",
        "comuna_id": 1,
        "puntos": 95,
        "nivel": "Vigía del barrio",
    },
    {
        "phone": "+56900000004",
        "alias": "Camila M.",
        "perfil_token": "seed-camila-m",
        "comuna_id": 1,
        "puntos": 60,
        "nivel": "Vigía del barrio",
    },
    {
        "phone": "+56900000005",
        "alias": "Vecino A1B2",
        "perfil_token": "seed-vecino-a1b2",
        "comuna_id": 1,
        "puntos": 25,
        "nivel": "Vecino atento",
    },
]


def seed_gamificacion(base_url: str, service_key: str) -> None:
    """Inserta vecinos demo de forma idempotente para poblar el ranking (#61)."""
    print("\nPoblando vecinos demo para ranking de gamificación (#61)...")
    for vecino in DEMO_GAMIFICACION_VECINOS:
        status, data = api_request(
            base_url,
            service_key,
            "POST",
            "/rest/v1/vecinos?on_conflict=phone",
            payload=vecino,
            extra_headers={"Prefer": "resolution=merge-duplicates,return=representation"},
        )
        if status not in (200, 201):
            raise RuntimeError(
                f"Error haciendo upsert en vecinos para {vecino['alias']} ({status}): {data}"
            )
        print(
            f"  [ok] {vecino['alias']}: {vecino['puntos']} pts ({vecino['nivel']})"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed de cuentas demo en Supabase")
    parser.add_argument(
        "--with-sample-tickets",
        action="store_true",
        help="Sube fotos de demo al bucket público e inserta tickets de ejemplo",
    )
    parser.add_argument(
        "--with-gamification",
        action="store_true",
        help="Inserta vecinos de ejemplo en public.vecinos para poblar el ranking (#61)",
    )
    parser.add_argument(
        "--fix-broken-urls",
        action="store_true",
        help="Sube fotos de demo y reemplaza URLs de example.supabase.co en public.tickets",
    )
    args = parser.parse_args()

    load_dotenv(ROOT_DIR / ".env")

    base_url = os.environ.get("SUPABASE_URL", "").strip()
    service_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    bucket = os.environ.get("SUPABASE_STORAGE_BUCKET", "fotos").strip() or "fotos"

    if not base_url or not service_key or "tu-proyecto.supabase.co" in base_url:
        print(
            "Error: configura SUPABASE_URL y SUPABASE_SERVICE_ROLE_KEY en .env "
            "antes de ejecutar este script.",
            file=sys.stderr,
        )
        return 1

    jefe_phone = os.environ.get("JEFE_CUADRILLA_PHONE", "").strip()
    if not jefe_phone or "X" in jefe_phone:
        jefe_phone = None

    demo_accounts = [
        {
            "email": os.environ.get("DEMO_EMAIL_ADMIN", "muni@guardared.demo"),
            "role": "admin_municipal",
            "phone": None,
            "comuna_id": 1,
            "empresa_id": None,
        },
        {
            "email": os.environ.get("DEMO_EMAIL_JEFE", "jefe@guardared.demo"),
            "role": "jefe_cuadrilla",
            "phone": jefe_phone,
            "comuna_id": 1,
            "empresa_id": 1,
        },
        {
            "email": os.environ.get("DEMO_EMAIL_OPERARIO", "operario@guardared.demo"),
            "role": "operario_poda",
            "phone": None,
            "comuna_id": 1,
            "empresa_id": 1,
        },
    ]

    print(f"Conectando a {base_url}...\n")
    for acc in demo_accounts:
        print(f"Cuenta demo ({acc['role']}): {acc['email']}")
        user_id = ensure_auth_user(base_url, service_key, acc["email"], acc["role"])
        upsert_profile(
            base_url,
            service_key,
            {
                "id": user_id,
                "role": acc["role"],
                "phone": acc["phone"],
                "comuna_id": acc["comuna_id"],
                "empresa_id": acc["empresa_id"],
            },
        )

    photo_urls: dict[str, str] | None = None
    if args.with_sample_tickets or args.fix_broken_urls:
        photo_urls = upload_demo_photos(base_url, service_key, bucket=bucket)

    if args.with_sample_tickets:
        seed_sample_tickets(base_url, service_key, bucket=bucket, photo_urls=photo_urls)

    if args.with_gamification:
        seed_gamificacion(base_url, service_key)

    if args.fix_broken_urls:
        fix_broken_ticket_urls(base_url, service_key, bucket=bucket, photo_urls=photo_urls)

    print("\nSeed completado correctamente.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
