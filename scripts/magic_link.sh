#!/usr/bin/env bash
# Genera enlaces de ingreso / códigos OTP de respaldo sin consumir cuota SMTP de Supabase (#67, #55).
#
# Uso:
#   ./scripts/magic_link.sh                  # genera para los 3 roles demo (muni, jefe, operario)
#   ./scripts/magic_link.sh muni             # admin_municipal
#   ./scripts/magic_link.sh jefe             # jefe_cuadrilla
#   ./scripts/magic_link.sh operario         # operario_poda
#   ./scripts/magic_link.sh correo@ejemplo.cl
#   ./scripts/magic_link.sh --prod muni      # contra el backend de producción (Cloud Run)

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROD_BACKEND="https://guardared-backend-440292224680.southamerica-west1.run.app"
FORCE_BACKEND=""
if [[ "${1:-}" == "--prod" ]]; then
  FORCE_BACKEND="$PROD_BACKEND"
  shift
fi
ENV_FILE="$ROOT_DIR/.env"

if [[ -f "$ENV_FILE" ]]; then
  set -a
  # shellcheck disable=SC1090
  source "$ENV_FILE"
  set +a
fi

if [[ -z "${ADMIN_SECRET:-}" ]]; then
  echo "Error: ADMIN_SECRET no está configurado en .env ni en el entorno." >&2
  exit 1
fi

# --prod gana sobre el BACKEND_BASE_URL del .env (que suele apuntar a localhost).
BACKEND_URL="${FORCE_BACKEND:-${BACKEND_BASE_URL:-http://127.0.0.1:8000}}"
BACKEND_URL="${BACKEND_URL%/}"

resolve_email() {
  case "$1" in
    muni|admin) echo "${DEMO_EMAIL_ADMIN:-muni@guardared.demo}" ;;
    jefe)       echo "${DEMO_EMAIL_JEFE:-jefe@guardared.demo}" ;;
    operario)   echo "${DEMO_EMAIL_OPERARIO:-operario@guardared.demo}" ;;
    *)          echo "$1" ;;
  esac
}

TARGETS=("$@")
if [[ ${#TARGETS[@]} -eq 0 ]]; then
  TARGETS=("muni" "jefe" "operario")
fi

for target in "${TARGETS[@]}"; do
  email="$(resolve_email "$target")"
  resp="$(curl -sS -w "\n%{http_code}" -X POST "$BACKEND_URL/api/auth/magic-link" \
    -H "Content-Type: application/json" \
    -H "X-Admin-Secret: $ADMIN_SECRET" \
    -d "{\"email\":\"$email\"}")"
  http_code="$(echo "$resp" | tail -n1)"
  body="$(echo "$resp" | sed '$d')"
  if [[ "$http_code" != "200" ]]; then
    echo "[$email] Error HTTP $http_code: $body" >&2
    exit 1
  fi
  python3 - "$body" <<'PY'
import json, sys
data = json.loads(sys.argv[1])
print(f"=== {data['email']} ===")
if data.get("email_otp"):
    print(f"OTP:  {data['email_otp']}")
print(f"Link: {data['action_link']}\n")
PY
done
