"""
schemas/chat.py — Pydantic request/response models for the /chat endpoint
"""

from pydantic import BaseModel


class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None


class ChatResponse(BaseModel):
    answer: str
    tool_called: str | None
    tool_args: dict | None
    session_id: str
    latency_ms: int
    source: str   # "mcp+db" | "out_of_scope" | "error"
