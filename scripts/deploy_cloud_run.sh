#!/usr/bin/env bash
# Despliega el backend FastAPI en Google Cloud Run (región Santiago por defecto, #53).
#
# Prerrequisitos:
#   - gcloud CLI autenticado (`gcloud auth login`)
#   - APIs habilitadas: run.googleapis.com, cloudbuild.googleapis.com, artifactregistry.googleapis.com
#   - Repositorio Docker en Artifact Registry (se crea si no existe)
#
# Uso:
#   GCP_PROJECT_ID=mi-proyecto ./scripts/deploy_cloud_run.sh
#   GCP_PROJECT_ID=mi-proyecto MIN_INSTANCES=1 ./scripts/deploy_cloud_run.sh  # sin cold start durante la demo
#
# Opcional: pasar ENV_VARS_FILE (YAML de variables/secretos) o configurar env vars en Cloud Run Console / Secret Manager.

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

GCP_PROJECT_ID="${GCP_PROJECT_ID:?Define GCP_PROJECT_ID (ej. GCP_PROJECT_ID=guardared-prod)}"
GCP_REGION="${GCP_REGION:-southamerica-west1}"
AR_REPO="${AR_REPO:-guardared}"
SERVICE_NAME="${SERVICE_NAME:-guardared-backend}"
MIN_INSTANCES="${MIN_INSTANCES:-0}"
IMAGE_TAG="${IMAGE_TAG:-$(git -C "$ROOT_DIR" rev-parse --short HEAD 2>/dev/null || date +%Y%m%d%H%M%S)}"
IMAGE_URI="${GCP_REGION}-docker.pkg.dev/${GCP_PROJECT_ID}/${AR_REPO}/${SERVICE_NAME}:${IMAGE_TAG}"

echo "==> Proyecto:   $GCP_PROJECT_ID"
echo "==> Región:     $GCP_REGION"
echo "==> Imagen:     $IMAGE_URI"
echo "==> Servicio:   $SERVICE_NAME (min-instances=$MIN_INSTANCES, max-instances=1)"

# 1. Asegurar repositorio en Artifact Registry
if ! gcloud artifacts repositories describe "$AR_REPO" \
  --project="$GCP_PROJECT_ID" \
  --location="$GCP_REGION" >/dev/null 2>&1; then
  echo "==> Creando repositorio Artifact Registry '$AR_REPO'..."
  gcloud artifacts repositories create "$AR_REPO" \
    --project="$GCP_PROJECT_ID" \
    --location="$GCP_REGION" \
    --repository-format=docker \
    --description="Imágenes Docker de GuardaRed"
fi

# 2. Construir imagen desde la raíz del repo (incluye contracts/python) usando Cloud Build
CLOUDBUILD_TMP="$(mktemp /tmp/guardared-cloudbuild-XXXXXX.yaml)"
trap 'rm -f "$CLOUDBUILD_TMP"' EXIT
cat > "$CLOUDBUILD_TMP" <<YAML
steps:
  - name: gcr.io/cloud-builders/docker
    args:
      - build
      - -f
      - backend/Dockerfile
      - -t
      - ${IMAGE_URI}
      - .
images:
  - ${IMAGE_URI}
YAML

echo "==> Construyendo y subiendo imagen con Cloud Build..."
gcloud builds submit "$ROOT_DIR" \
  --project="$GCP_PROJECT_ID" \
  --region="$GCP_REGION" \
  --config="$CLOUDBUILD_TMP"

# 3. Desplegar en Cloud Run con facturación por instancia (--no-cpu-throttling)
#    para no cortar BackgroundTasks (FFmpeg, Gemini, oficio PDF) tras devolver 200 OK.
DEPLOY_ARGS=(
  run deploy "$SERVICE_NAME"
  --project="$GCP_PROJECT_ID"
  --region="$GCP_REGION"
  --image="$IMAGE_URI"
  --platform=managed
  --allow-unauthenticated
  --port=8080
  --cpu=1
  --memory=1Gi
  --no-cpu-throttling
  --cpu-boost
  --min-instances="$MIN_INSTANCES"
  --max-instances=1
  --concurrency=20
  --timeout=300
)

if [[ -n "${ENV_VARS_FILE:-}" ]]; then
  DEPLOY_ARGS+=(--env-vars-file="$ENV_VARS_FILE")
fi

echo "==> Desplegando en Cloud Run..."
gcloud "${DEPLOY_ARGS[@]}"

SERVICE_URL="$(gcloud run services describe "$SERVICE_NAME" \
  --project="$GCP_PROJECT_ID" \
  --region="$GCP_REGION" \
  --format='value(status.url)')"

echo ""
echo "================================================================"
echo "Backend desplegado en: $SERVICE_URL"
echo "Health check:          $SERVICE_URL/health"
echo "Webhook Meta:          $SERVICE_URL/webhook/whatsapp"
echo "Tool ElevenLabs:       $SERVICE_URL/api/tickets/{ticket_id}/aceptar-orden"
echo "================================================================"
echo "Recuerda actualizar:"
echo "  1. NEXT_PUBLIC_API_URL en Vercel -> $SERVICE_URL"
echo "  2. APP_BASE_URL (URL de Vercel) y BACKEND_BASE_URL ($SERVICE_URL) en Cloud Run"
echo "  3. Supabase Auth -> URL Configuration (Site URL y Redirect URLs exactas)"
echo "  4. Meta WhatsApp Cloud API -> Callback URL ($SERVICE_URL/webhook/whatsapp)"
echo "  5. ElevenLabs -> tool aceptar_orden ($SERVICE_URL/api/tickets/{ticket_id}/aceptar-orden)"
