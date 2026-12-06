#!/usr/bin/env bash
# Levanta un túnel público (cloudflared) hacia el backend y apunta el webhook de
# WhatsApp de Meta a la nueva URL. Úsalo cada vez que reinicies el túnel: la URL de
# trycloudflare.com cambia en cada arranque.
#
# Requisitos: cloudflared, curl, python3 y en el .env de la raíz:
#   WHATSAPP_TOKEN, WHATSAPP_APP_SECRET, WHATSAPP_VERIFY_TOKEN (WHATSAPP_GRAPH_VERSION opcional)
# Uso: scripts/tunel.sh [puerto]   (por defecto 8000; el backend debe estar corriendo)
set -euo pipefail

RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
PUERTO="${1:-8000}"
LOG="$(mktemp -t guardared-tunel.XXXXXX.log)"

set -a
# shellcheck disable=SC1091
. "$RAIZ/.env"
set +a
: "${WHATSAPP_TOKEN:?Falta WHATSAPP_TOKEN en .env}"
: "${WHATSAPP_APP_SECRET:?Falta WHATSAPP_APP_SECRET en .env}"
: "${WHATSAPP_VERIFY_TOKEN:?Falta WHATSAPP_VERIFY_TOKEN en .env}"
GRAPH="https://graph.facebook.com/${WHATSAPP_GRAPH_VERSION:-v25.0}"

curl -sf "http://127.0.0.1:$PUERTO/health" >/dev/null || {
  echo "El backend no responde en el puerto $PUERTO. Levántalo primero (uvicorn app.main:app)." >&2
  exit 1
}

PID=""
trap '[ -n "$PID" ] && kill "$PID" 2>/dev/null; rm -f "$LOG"' EXIT

# Cloudflare limita la creación de túneles rápidos (429): reintenta con espera.
URL=""
for intento in 1 2 3 4 5 6; do
  cloudflared tunnel --no-autoupdate --url "http://127.0.0.1:$PUERTO" >"$LOG" 2>&1 &
  PID=$!
  for _ in $(seq 1 30); do
    URL="$(grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' "$LOG" | tail -1 || true)"
    [ -n "$URL" ] && break
    kill -0 "$PID" 2>/dev/null || break
    sleep 1
  done
  [ -n "$URL" ] && break
  kill "$PID" 2>/dev/null || true
  echo "Intento $intento sin URL ($(grep -o '429' "$LOG" | head -1 || echo 'error')); reintento en 60 s…" >&2
  sleep 60
done
[ -n "$URL" ] || { echo "No se pudo crear el túnel. Log:" >&2; cat "$LOG" >&2; exit 1; }
echo "Túnel: $URL"

# El DNS del subdominio nuevo tarda unos segundos en propagarse.
CALLBACK="$URL/webhook/whatsapp"
for _ in $(seq 1 60); do
  R="$(curl -s --max-time 5 "$CALLBACK?hub.mode=subscribe&hub.verify_token=$WHATSAPP_VERIFY_TOKEN&hub.challenge=ok" || true)"
  [ "$R" = "ok" ] && break
  sleep 2
done
[ "${R:-}" = "ok" ] || { echo "El webhook no responde a través del túnel ($CALLBACK)." >&2; exit 1; }

APP_ID="$(curl -s "$GRAPH/debug_token?input_token=$WHATSAPP_TOKEN" -H "Authorization: Bearer $WHATSAPP_TOKEN" \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["data"]["app_id"])')"
RESP="$(curl -s -X POST "$GRAPH/$APP_ID/subscriptions" \
  --data-urlencode "object=whatsapp_business_account" \
  --data-urlencode "callback_url=$CALLBACK" \
  --data-urlencode "verify_token=$WHATSAPP_VERIFY_TOKEN" \
  --data-urlencode "fields=messages" \
  --data-urlencode "access_token=$APP_ID|$WHATSAPP_APP_SECRET")"
case "$RESP" in
  *'"success":true'*) echo "Webhook de Meta apuntando a $CALLBACK" ;;
  *) echo "Meta rechazó el cambio de webhook: $RESP" >&2; exit 1 ;;
esac

echo "Túnel activo. Ctrl+C para cerrarlo."
wait "$PID"
