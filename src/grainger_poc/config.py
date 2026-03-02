"""
config.py — Pydantic BaseSettings (single source of truth for all env vars)
"""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    groq_api_key: str
    mcp_base_url: str = "http://localhost:8001/sse"
    database_url: str = "sqlite:///./grainger.db"
    model: str = "llama-3.3-70b-versatile"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
