# syntax=docker/dockerfile:1.7

# ---------- Etapa 1: construcción de dependencias ----------
FROM python:3.12-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt .
RUN pip install --upgrade pip \
 && pip install -r requirements.txt \
 # Elimina cabeceras, pruebas y cachés innecesarias para adelgazar la imagen
 && find /opt/venv -type d \( -name "tests" -o -name "__pycache__" \) -prune -exec rm -rf {} + \
 && find /opt/venv -name "*.pyc" -delete

# ---------- Etapa 2: imagen de ejecución ----------
FROM python:3.12-slim AS runtime

LABEL org.opencontainers.image.title="quantum-circuit-playground" \
      org.opencontainers.image.description="Simulador interactivo de circuitos cuánticos (FastAPI + NumPy)" \
      org.opencontainers.image.version="1.0.0"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    PORT=8000 \
    WEB_CONCURRENCY=2

# Usuario sin privilegios ni shell de login
RUN groupadd --system --gid 10001 appuser \
 && useradd --system --uid 10001 --gid appuser --no-create-home --shell /usr/sbin/nologin appuser

WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY --chown=root:root app ./app
COPY --chown=root:root static ./static

USER appuser
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import os, urllib.request, sys; sys.exit(0 if urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8000\")}/api/health', timeout=2).status == 200 else 1)"

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --workers ${WEB_CONCURRENCY} --proxy-headers --no-server-header --timeout-keep-alive 5"]
