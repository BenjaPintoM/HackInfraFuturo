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

## Respaldo de inicio de sesión (sin SMTP)

Si Supabase alcanza el límite de envíos de correo durante la demo, genera un enlace o código OTP directo con `ADMIN_SECRET`:

```bash
curl -X POST http://localhost:8000/api/auth/magic-link \
  -H "Content-Type: application/json" \
  -H "X-Admin-Secret: <TU_ADMIN_SECRET>" \
  -d '{"email": "muni@guardared.demo"}'
```

Abre el `action_link` devuelto en el navegador (redirige a `/auth/callback` y luego según el rol) o ingresa el `email_otp` en la tarjeta *Iniciar sesión* de la home.
