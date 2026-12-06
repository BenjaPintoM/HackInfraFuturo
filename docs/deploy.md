# Despliegue en producción (#53)

Arquitectura recomendada para el MVP de GuardaRed:
- **Backend FastAPI:** Google Cloud Run (`southamerica-west1`, Santiago) — 1 vCPU, 1 GiB RAM, `--no-cpu-throttling`, `--cpu-boost`, `--max-instances=1`.
- **Frontend Next.js 16:** Vercel Hobby (`Root Directory = web`).
- **Base de datos, Auth, Storage y Realtime:** Supabase Cloud.

> Por qué `--no-cpu-throttling` y `--max-instances=1`: FastAPI devuelve `200 OK` rápido al webhook de Meta y corre en `BackgroundTasks` FFmpeg + OpenCV + Gemini + `xhtml2pdf`; con facturación por solicitud la CPU se frena al responder. Además `_vistos` y `_candados` viven en memoria del proceso, por lo que una sola instancia evita duplicados.

---

## 1. Desplegar Backend en Google Cloud Run

### Opción A — Manual con script (`scripts/deploy_cloud_run.sh`)

1. Habilitar APIs en tu proyecto GCP (una sola vez):
   ```bash
   gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
     --project="$GCP_PROJECT_ID"
   ```
2. Ejecutar el script desde la raíz del repo:
   ```bash
   GCP_PROJECT_ID=<tu-proyecto-gcp> ./scripts/deploy_cloud_run.sh
   ```
   Para la presentación en vivo (sin cold start):
   ```bash
   GCP_PROJECT_ID=<tu-proyecto-gcp> MIN_INSTANCES=1 ./scripts/deploy_cloud_run.sh
   ```
3. Cargar las variables/secretos en Cloud Run (ver `.env.example`) y verificar:
   ```bash
   curl -sS https://<url-cloud-run>/health
   ```

### Opción B — GitHub Actions (`Deploy Backend (Cloud Run)`)

El workflow `.github/workflows/deploy-backend.yml` se ejecuta bajo demanda (**Actions → Deploy Backend (Cloud Run) → Run workflow**). Solo requiere configurar en el repositorio:
- **Secrets faltantes de GCP:** `GCP_PROJECT_ID`, `GCP_WORKLOAD_IDENTITY_PROVIDER`, `GCP_SERVICE_ACCOUNT` *(los 18 secretos de la app ya están cargados)*.
- **Variables (`Settings → Secrets and variables → Actions → Variables`):** `APP_BASE_URL` (URL de Vercel), `BACKEND_BASE_URL` (URL de Cloud Run) y opcionalmente `CORS_ORIGINS`.

---

## 2. Desplegar Frontend en Vercel Hobby

1. Importar `BenjaPintoM/HackInfraFuturo` en [vercel.com/new](https://vercel.com/new).
2. Configurar **Root Directory:** `web`.
3. Cargar estas variables de entorno en Vercel:
   - `NEXT_PUBLIC_SUPABASE_URL`
   - `NEXT_PUBLIC_SUPABASE_ANON_KEY`
   - `NEXT_PUBLIC_API_URL` = `https://<url-cloud-run>` (sin `/` final)
   - `NEXT_PUBLIC_WHATSAPP_NUMBER` = número de Meta sin `+`
   - `NEXT_PUBLIC_CARTO_KEY` = key de producción de CARTO Basemaps (restringida en `dashboard.basemaps.carto.com` al host de Vercel, p. ej. `guardared.vercel.app`)
4. Desplegar y anotar la URL final (`https://<tu-app>.vercel.app`).

---

## 3. Conectar URLs fijas (una sola vez)

1. **Cloud Run:** actualizar `APP_BASE_URL=https://<tu-app>.vercel.app` y `BACKEND_BASE_URL=https://<url-cloud-run>` (el backend habilita CORS automáticamente para `APP_BASE_URL`).
2. **Supabase Auth → URL Configuration:**
   - **Site URL:** `https://<tu-app>.vercel.app`
   - **Redirect URLs (exactas, sin comodines):** `https://<tu-app>.vercel.app/auth/callback` y `http://localhost:3000/auth/callback`
3. **Meta WhatsApp Cloud API → Webhooks:**
   - **Callback URL:** `https://<url-cloud-run>/webhook/whatsapp`
   - **Verify Token:** mismo valor de `WHATSAPP_VERIFY_TOKEN`
4. **ElevenLabs → Agente `GuardaRed Despacho` → Tool `aceptar_orden`:**
   - **URL:** `https://<url-cloud-run>/api/tickets/{ticket_id}/aceptar-orden`
   - **Header `X-Tool-Secret`:** mismo valor de `TOOL_SECRET`

---

## 4. Prueba de humo en producción

1. `GET https://<url-cloud-run>/health` → `{"status":"ok","service":"guardared-backend",...}`.
2. Abrir `https://<tu-app>.vercel.app` → iniciar sesión con `muni@guardared.demo` → confirmar mapa **CARTO Voyager** y `MONITOREO EN VIVO`.
3. Enviar video + ubicación por WhatsApp → confirmar llegada en tiempo real al mapa → aprobar despacho → probar voz IA o aceptar orden en `/cuadrilla` → subir foto del después → verificar cierre y descarga del oficio PDF.
