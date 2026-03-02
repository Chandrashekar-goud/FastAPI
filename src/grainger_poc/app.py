"""
app.py — App factory: lifespan, CORS, router includes, static mount
"""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from grainger_poc.config import settings
from grainger_poc.database import init_db
from grainger_poc.routers import chat, inventory

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    logger.info("grainger_poc DB ready")
    logger.info("MCP Server expected at: %s", settings.mcp_base_url)
    yield


def create_app() -> FastAPI:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    )

    app = FastAPI(
        title="Grainger Inventory Intelligence",
        description="FastAPI + MCP SSE + Groq — AI-powered inventory Q&A",
        version="2.0.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(chat.router)
    app.include_router(inventory.router)

    # Serve static files (demo_ui.html)
    static_dir = Path(__file__).resolve().parent.parent.parent / "static"
    if static_dir.is_dir():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    return app
