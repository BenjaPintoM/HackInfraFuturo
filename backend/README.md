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
