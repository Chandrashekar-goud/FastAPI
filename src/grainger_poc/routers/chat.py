"""
routers/chat.py — POST /chat and GET /health endpoints
"""

import json
import time
import uuid

from fastapi import APIRouter, Depends, HTTPException
from mcp.client.sse import sse_client
from mcp.client.session import ClientSession
from sqlalchemy.orm import Session

from grainger_poc.config import settings
from grainger_poc.database import get_db
from grainger_poc.models import QueryLog
from grainger_poc.schemas.chat import ChatRequest, ChatResponse
from grainger_poc.services.llm import chat_with_tools

router = APIRouter()


@router.get("/health")
async def health():
    """Check FastAPI and MCP server connectivity."""
    mcp_status = "unknown"
    mcp_tools  = []
    try:
        async with sse_client(settings.mcp_base_url) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools_result = await session.list_tools()
                mcp_tools    = [t.name for t in tools_result.tools]
                mcp_status   = f"ok — {len(mcp_tools)} tools"
    except Exception as e:
        mcp_status = f"unreachable ({str(e)[:80]})"

    return {
        "fastapi":    "ok",
        "mcp_server": mcp_status,
        "mcp_url":    settings.mcp_base_url,
        "mcp_tools":  mcp_tools,
        "model":      settings.model,
    }


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, db: Session = Depends(get_db)):
    if not request.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty.")
    if len(request.message) > 2000:
        raise HTTPException(status_code=400, detail="Message too long (max 2000 characters).")

    session_id = request.session_id or str(uuid.uuid4())
    start      = time.time()
    result     = await chat_with_tools(request.message)
    latency_ms = int((time.time() - start) * 1000)

    log = QueryLog(
        log_id=str(uuid.uuid4()),
        session_id=session_id,
        user_query=request.message,
        tool_called=result["tool_called"],
        tool_args=json.dumps(result["tool_args"]) if result["tool_args"] else None,
        result_summary=(result["answer"] or "")[:500],
        latency_ms=latency_ms,
    )
    db.add(log)
    db.commit()

    return ChatResponse(
        answer=result["answer"],
        tool_called=result["tool_called"],
        tool_args=result["tool_args"],
        session_id=session_id,
        latency_ms=latency_ms,
        source=result["source"],
    )
