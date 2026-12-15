# syntax=docker/dockerfile:1
# Imagen de la demo pública de jobbot (D75). Dos fases: Node compila la interfaz y la imagen final solo lleva Python,
# así Node y node_modules (cientos de MB) no llegan a la imagen que se publica.

# --- Fase 1: compilar la interfaz (Angular) ---------------------------------------------------------------------------
FROM node:24-slim AS interfaz
WORKDIR /src/frontend
# Primero solo las dependencias: mientras package*.json no cambie, Docker reutiliza esta capa y no reinstala
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
# angular.json compila en ../jobbot/web/static, es decir, /src/jobbot/web/static
RUN npm run build

# --- Fase 2: la app (Python + Chromium para el PDF del CV) ------------------------------------------------------------
FROM python:3.13-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
WORKDIR /app

COPY requirements.txt ./
# Playwright trae su propio Node, que en la imagen slim necesita libatomic1 antes de poder instalar nada; después,
# --with-deps instala las librerías del sistema que necesita Chromium. --only-shell: solo el Chromium sin ventana,
# que es el que usa el PDF (el completo duplicaría el peso)
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 && rm -rf /var/lib/apt/lists/* \
    && pip install --require-hashes -r requirements.txt && playwright install --with-deps --only-shell chromium

COPY jobbot/ jobbot/
COPY plantilla/ plantilla/
COPY jobbot.py cv_base.example.json ./
COPY --from=interfaz /src/jobbot/web/static jobbot/web/static

# Sin root: si alguien rompiera la app, no tendría permisos sobre el contenedor
RUN useradd --create-home jobbot && mkdir /data && chown jobbot /data
USER jobbot

# Demo: datos en /data (se pierden al reiniciar; al arrancar se cargan las ofertas inventadas, D77) y el CV ficticio
# de la demo, nunca el tuyo
ENV JOBBOT_DEMO=1 \
    JOBBOT_DATA=/data \
    CV_FILE=/app/jobbot/datos_demo/cv_demo.json
EXPOSE 8000
# 0.0.0.0: dentro del contenedor, 127.0.0.1 solo lo vería el propio contenedor
CMD ["python", "jobbot.py", "web", "--host", "0.0.0.0"]
