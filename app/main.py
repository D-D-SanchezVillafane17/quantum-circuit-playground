"""Punto de entrada ASGI: API REST + frontend estático en el mismo origen."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.api.routes import router
from app.middleware import BodySizeLimitMiddleware, SecurityHeadersMiddleware

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
MAX_BODY_BYTES = int(os.getenv("QCP_MAX_BODY_BYTES", "65536"))


def _env_flag(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    """422 sin reflejar los valores recibidos (evita eco de datos y fallos con NaN/Infinity)."""
    errors = [
        {"loc": list(err.get("loc", ())), "msg": str(err.get("msg", "")), "type": str(err.get("type", ""))}
        for err in exc.errors()
    ]
    return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, content={"detail": errors})


def create_app() -> FastAPI:
    docs_enabled = _env_flag("QCP_ENABLE_DOCS", True)
    app = FastAPI(
        title="Quantum Circuit Playground",
        description="Simulador de circuitos cuánticos (vector de estado, NumPy puro).",
        version=__version__,
        docs_url="/docs" if docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )
    # Orden: el último añadido es el más externo.
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=MAX_BODY_BYTES)
    app.add_middleware(SecurityHeadersMiddleware)

    app.add_exception_handler(RequestValidationError, validation_error_handler)

    app.include_router(router)
    # Montado al final: las rutas /api/* tienen prioridad sobre los estáticos.
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
    return app


app = create_app()
