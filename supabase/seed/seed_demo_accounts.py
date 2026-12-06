#!/usr/bin/env python3
"""Seed de cuentas demo para GuardaRed en Supabase.

Crea (de forma idempotente) las 3 cuentas institucionales en auth.users y sus
filas correspondientes en public.profiles:
  - admin_municipal (comuna_id = 1)
  - jefe_cuadrilla  (comuna_id = 1, empresa_id = 1)
  - operario_poda   (comuna_id = 1, empresa_id = 1)

Opcionalmente (--with-sample-tickets) inserta tickets de ejemplo desde
contracts/ejemplos/ para poblar el mapa durante el desarrollo.

Uso:
  python3 supabase/seed/seed_demo_accounts.py
  python3 supabase/seed/seed_demo_accounts.py --with-sample-tickets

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


def seed_sample_tickets(base_url: str, service_key: str) -> None:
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


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed de cuentas demo en Supabase")
    parser.add_argument(
        "--with-sample-tickets",
        action="store_true",
        help="Inserta también tickets de ejemplo desde contracts/ejemplos/",
    )
    args = parser.parse_args()

    load_dotenv(ROOT_DIR / ".env")

    base_url = os.environ.get("SUPABASE_URL", "").strip()
    service_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()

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

    if args.with_sample_tickets:
        seed_sample_tickets(base_url, service_key)

    print("\nSeed completado correctamente.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
