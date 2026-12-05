"""
OmniDash v2 ASGI Entrypoint.
Exposes the FastAPI application for Uvicorn and Gunicorn.
"""

from v2.backend.main import app

__all__ = ["app"]
