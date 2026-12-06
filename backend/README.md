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

`VISION_PROVIDERS` define el orden de preferencia (por defecto `mistral,gemini`). Si un proveedor falla, el pipeline usa el siguiente:

| Variable | Uso |
|---|---|
| `MISTRAL_API_KEY`, `MISTRAL_VISION_MODEL` | Principal (`mistral-medium-latest`) |
| `GEMINI_API_KEY`, `GEMINI_VISION_MODEL` | Respaldo (`gemini-3.5-flash-lite`, endpoint compatible con OpenAI) |

Ambos reciben el mismo prompt y el mismo JSON Schema del contrato. Si todos fallan, el ticket solo se descarta cuando **todos** devolvieron salidas inválidas. Ante falta de saldo, una key inválida o un servicio caído, se queda en `recibido`.
