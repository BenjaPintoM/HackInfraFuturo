# Imagen de producción para GuardaRed Backend (Google Cloud Run) — #53
# Construir siempre desde la raíz del repositorio para incluir `contracts/python`:
#   docker build -f backend/Dockerfile -t guardared-backend .

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8080

# Dependencias del sistema:
# - ffmpeg: extracción de fotogramas en app/ia/frames.py
# - libglib2.0-0: runtime compartido por opencv-python-headless
# - fonts-dejavu-core: tipografía UTF-8 (acentos/ñ) para oficios PDF con xhtml2pdf
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ffmpeg \
        libglib2.0-0 \
        fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Instalar dependencias Python aprovechando la caché de capas
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --upgrade pip \
    && pip install -r ./backend/requirements.txt

# Copiar el contrato compartido (referenciado por backend/app/contrato.py) y el backend
COPY contracts/python ./contracts/python
COPY contracts/contrato.schema.json ./contracts/contrato.schema.json
COPY backend/app ./backend/app
COPY backend/demo_cache ./backend/demo_cache

# Usuario sin privilegios
RUN useradd --create-home --uid 10001 guardared \
    && chown -R guardared:guardared /app
USER guardared

WORKDIR /app/backend

EXPOSE 8080

# --workers 1 preserva en memoria _vistos (deduplicación Meta) y _candados (ingesta WhatsApp).
# En Cloud Run desplegar siempre con --no-cpu-throttling y --max-instances=1 (#53).
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080} --workers 1 --proxy-headers --forwarded-allow-ips='*'"]
