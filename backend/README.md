# Backend (FastAPI)

## Instalación local

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Ejecución

Asegúrate de tener un archivo `.env` en la raíz del repositorio (copiado desde `.env.example`):

```bash
uvicorn app.main:app --reload --port 8000
```

Verificación rápida: `GET http://localhost:8000/health`

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

Pipeline de IA con un video local (sin Supabase): `python -m app.ia video.mp4 <lat> <lng>`.

## Proveedores de visión

`VISION_PROVIDERS` define el orden de preferencia (por defecto solo `gemini`). Si un proveedor falla, el pipeline usa el siguiente:

| Variable | Uso |
|---|---|
| `GEMINI_API_KEY`, `GEMINI_VISION_MODEL` | Principal (`gemini-3.5-flash-lite`, endpoint compatible con OpenAI; créditos de Google Cloud) |
| `MISTRAL_API_KEY`, `MISTRAL_VISION_MODEL` | Opcional (`mistral-medium-latest`). La API responde 402 `billing_wallet_depleted` pese al crédito; se activa con `VISION_PROVIDERS=mistral,gemini` |

`gemini-3.8-flash` también funciona con el mismo esquema, pero tarda ~10 s por llamada contra ~2-3 s de `flash-lite` con el mismo resultado en las pruebas.

Ambos reciben el mismo prompt y el mismo JSON Schema del contrato. Si todos fallan, el ticket solo se descarta cuando **todos** devolvieron salidas inválidas. Ante falta de saldo, una key inválida o un servicio caído, se queda en `recibido`.

## Modo demo (#22)

`DEMO=1` protege la demo en vivo ante fallas de red o de la IA. La visión, el clima y la verificación de la foto del después pasan por `app/ia/demo.py`:

1. Si ya existe una grabación para esa entrada (mismo video, mismas coordenadas o mismas fotos), se reproduce al instante.
2. Si no existe, se llama al servicio real y su respuesta se graba en `backend/demo_cache/`.
3. Si el servicio real falla, se usa el escenario de respaldo `_default.json`, que deja el caso como crítico.

Con `DEMO=0`, que es el valor por defecto, no se lee ni se escribe nada en disco. El detalle y cómo grabar el video de la demo están en [`demo_cache/README.md`](demo_cache/README.md).

## Oficio PDF (#15)

Cuando la IA confirma el despeje con la foto del después y el ticket pasa a `cerrado`, se emite el oficio de respaldo en segundo plano:

1. Gemini (`GEMINI_TEXT_MODEL`) redacta el párrafo de resumen **solo** con los hechos del ticket; nunca recibe el teléfono del vecino. Si la IA falla, se usa un resumen determinista y el oficio sale igual.
2. La plantilla `app/templates/oficio.html` (Jinja2) se convierte a PDF con `xhtml2pdf`, que es Python puro y no necesita pango ni cairo en el servidor. El PDF incluye las fotos del antes y del después, la ubicación, el análisis, el riesgo y el pronóstico.
3. Se sube a `fotos/oficios/<id>.pdf` y la URL queda en `tickets.oficio_url`, que el dashboard muestra como "Oficio PDF".

El encabezado usa `OFICIO_MUNICIPALIDAD`. Para reintentar o regenerar el oficio de un ticket cerrado:

```bash
curl -X POST http://localhost:8000/api/tickets/42/oficio -H "X-Tool-Secret: $TOOL_SECRET"
```

## Respaldo de inicio de sesión sin SMTP (#18, #55, #67)

El SMTP integrado de Supabase Auth tiene un tope de **2 correos por hora**. Para la demo de la hackathon se optó por operar con el respaldo directo `POST /api/auth/magic-link` (autenticado con `ADMIN_SECRET`) en lugar de configurar un dominio + Custom SMTP, evitando demoras de entrega o carpetas de spam durante la presentación en vivo. Para el despliegue productivo post-hackathon (#53), se recomienda activar Custom SMTP en Supabase con Brevo (300 correos/día gratis) o Resend (con dominio propio).

### Atajo rápido para los ensayos y la demo

Con `ADMIN_SECRET` configurado en `.env` y el backend corriendo:

```bash
./scripts/magic_link.sh          # genera link + OTP para muni, jefe y operario
./scripts/magic_link.sh muni     # solo admin_municipal -> /dashboard
./scripts/magic_link.sh jefe     # solo jefe_cuadrilla  -> /cuadrilla
./scripts/magic_link.sh operario # solo operario_poda   -> /cuadrilla
```

O directamente con `curl`:

```bash
curl -X POST http://localhost:8000/api/auth/magic-link \
  -H "Content-Type: application/json" \
  -H "X-Admin-Secret: $ADMIN_SECRET" \
  -d '{"email": "muni@guardared.demo"}'
```

Abre el `action_link` devuelto en el navegador (redirige a `/auth/callback` y luego según el rol) o ingresa el `email_otp` en la tarjeta *Iniciar sesión* de la home. No consume cuota SMTP de Supabase.
