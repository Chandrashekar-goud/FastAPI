"""
grainger_poc/main.py
FastAPI + MCP Client (SSE) + Groq (llama-3.3-70b-versatile)

Architecture:
  User → FastAPI /chat → Groq decides tool → MCP SSE Client
       → SSE Protocol → Grainger_MCP Server (port 8001)
       → SQLite DB → result → Groq summarises → answer

Start order:
  Terminal 1: cd Grainger_MCP && python3 main.py   (MCP on :8001)
  Terminal 2: cd grainger_poc && python3 main.py   (FastAPI on :8000)
  Browser:    open demo_ui.html
"""

import json
import os
import re
import time
import uuid
from contextlib import asynccontextmanager

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from groq import Groq
from mcp.client.sse import sse_client
from mcp.client.session import ClientSession
from mcp import types as mcp_types
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload

from database import SessionLocal, get_db, init_db
from models import InventoryItem, Product, PurchaseOrder, QueryLog, Supplier, Warehouse

load_dotenv()

groq_client = Groq(api_key=os.getenv("GROQ_API_KEY"))
MCP_SSE_URL = os.getenv("MCP_BASE_URL", "http://localhost:8001/sse")
MODEL       = "llama-3.3-70b-versatile"

OUT_OF_SCOPE_MSG = (
    "That's outside what I can answer right now. "
    "This app currently covers inventory levels, warehouse health, "
    "purchase orders, suppliers, and product catalog. "
    "The app is evolving — more capabilities are on the way! 🚀"
)

# ── Groq tool schemas ─────────────────────────────────────────────────────────
TOOLS_SCHEMA = [
    {"type": "function", "function": {
        "name": "get_low_stock_items",
        "description": "Return inventory items at or below reorder point. Use for low stock, shortage, or reorder questions.",
        "parameters": {"type": "object", "properties": {
            "warehouse_id": {"type": "string", "description": "CHI, ATL, DAL, LAX, or NYC. Omit for all."},
            "category":     {"type": "string", "description": "PPE, Electrical, Tools, Janitorial, or Storage"},
            "limit":        {"type": "integer"},
        }},
    }},
    {"type": "function", "function": {
        "name": "get_inventory_by_product",
        "description": "Get stock levels for a specific product across all warehouses.",
        "parameters": {"type": "object", "properties": {
            "product_name": {"type": "string"},
            "product_id":   {"type": "string"},
        }},
    }},
    {"type": "function", "function": {
        "name": "get_warehouse_summary",
        "description": "Get inventory health summary for one warehouse.",
        "parameters": {"type": "object", "required": ["warehouse_id"], "properties": {
            "warehouse_id": {"type": "string", "description": "CHI, ATL, DAL, LAX, or NYC"},
        }},
    }},
    {"type": "function", "function": {
        "name": "get_open_purchase_orders",
        "description": "List open purchase orders (pending, confirmed, or shipped).",
        "parameters": {"type": "object", "properties": {
            "warehouse_id":  {"type": "string"},
            "supplier_name": {"type": "string"},
            "status":        {"type": "string", "enum": ["pending", "confirmed", "shipped"]},
        }},
    }},
    {"type": "function", "function": {
        "name": "get_supplier_reliability",
        "description": "Get reliability score and PO history for a supplier.",
        "parameters": {"type": "object", "required": ["supplier_name"], "properties": {
            "supplier_name": {"type": "string"},
        }},
    }},
    {"type": "function", "function": {
        "name": "search_products",
        "description": "Search product catalog by keyword.",
        "parameters": {"type": "object", "required": ["keyword"], "properties": {
            "keyword":  {"type": "string"},
            "category": {"type": "string"},
            "limit":    {"type": "integer"},
        }},
    }},
    {"type": "function", "function": {
        "name": "list_suppliers",
        "description": "List all suppliers. Use when asked about supplier count or vendor list.",
        "parameters": {"type": "object", "properties": {}},
    }},
]

SYSTEM_PROMPT = """You are an AI inventory assistant for Grainger industrial supply.
You query ONLY real data from the database across 5 warehouses: CHI, ATL, DAL, LAX, NYC.

Tool call rules:
- warehouse_id: use ONLY CHI, ATL, DAL, LAX, NYC — never "ALL" or empty string
- limit: integer only (e.g. 20) — never a string
- Optional fields: omit entirely if not needed — never pass empty strings
- ALWAYS use a tool for inventory questions. Never answer from general knowledge.
- If no tool fits, do NOT answer — the system will handle it."""


# ── MCP SSE Client ────────────────────────────────────────────────────────────

async def call_mcp_tool(tool_name: str, tool_args: dict) -> str:
    """Call a tool on the MCP server via SSE transport (MCP protocol)."""

    # Sanitize args
    clean = {k: v for k, v in tool_args.items() if v is not None and v != ""}
    wh = clean.get("warehouse_id", "")
    if isinstance(wh, str) and wh.upper() not in ("CHI", "ATL", "DAL", "LAX", "NYC"):
        clean.pop("warehouse_id", None)
    if "limit" in clean:
        try:
            clean["limit"] = min(int(clean["limit"]), 50)
        except (ValueError, TypeError):
            clean["limit"] = 20

    print(f"[MCP] → {tool_name}({clean})")

    async with sse_client(MCP_SSE_URL) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(tool_name, clean)

    # Extract text from MCP result content
    if result.content:
        parts = []
        for item in result.content:
            if hasattr(item, "text"):
                parts.append(item.text)
            else:
                parts.append(str(item))
        output = "\n".join(parts)
    else:
        output = json.dumps({"error": "Empty result from MCP tool"})

    print(f"[MCP] ← {len(output)} chars returned")
    return output


def parse_failed_generation(error_str: str):
    """Extract tool name + args from Groq's malformed tool call error."""
    try:
        fg_match = re.search(r"'failed_generation':\s*'(.*?)'(?:\}|,)", error_str, re.DOTALL)
        if not fg_match:
            return None, None
        fg = fg_match.group(1)
        match = re.search(r'<function=([a-zA-Z_]+)\s*(\{.*?\})\s*(?:</function>|$)', fg, re.DOTALL)
        if not match:
            return None, None
        tool_name = match.group(1)
        valid = [t["function"]["name"] for t in TOOLS_SCHEMA]
        if tool_name not in valid:
            return None, None
        return tool_name, json.loads(match.group(2))
    except Exception:
        return None, None


# ── Core chat ─────────────────────────────────────────────────────────────────

async def chat_with_tools(user_message: str) -> dict:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user",   "content": user_message},
    ]
    tool_called    = None
    tool_args_used = None

    try:
        # Round 1 — Groq selects which tool to call
        response = groq_client.chat.completions.create(
            model=MODEL,
            messages=messages,
            tools=TOOLS_SCHEMA,
            tool_choice="auto",
            max_tokens=1024,
        )
        msg = response.choices[0].message

        if msg.tool_calls:
            tool_call      = msg.tool_calls[0]
            tool_called    = tool_call.function.name
            tool_args_used = json.loads(tool_call.function.arguments)

            print(f"[Groq] → Selected tool: {tool_called}")

            # ── MCP CALL — tool executed on remote MCP server via SSE ──
            tool_result = await call_mcp_tool(tool_called, tool_args_used)

            # Round 2 — Groq turns DB result into natural language
            messages.append(msg)
            messages.append({
                "role":         "tool",
                "tool_call_id": tool_call.id,
                "content":      tool_result,
            })
            final = groq_client.chat.completions.create(
                model=MODEL, messages=messages, max_tokens=1024,
            )
            return {
                "answer":      final.choices[0].message.content,
                "tool_called": tool_called,
                "tool_args":   tool_args_used,
                "source":      "mcp+db",
            }
        else:
            return {
                "answer":      OUT_OF_SCOPE_MSG,
                "tool_called": None,
                "tool_args":   None,
                "source":      "out_of_scope",
            }

    except Exception as e:
        error_str = str(e)
        print(f"[WARN] Error: {error_str[:150]}")

        # Try to self-heal malformed Groq tool calls
        tool_called, tool_args_used = parse_failed_generation(error_str)
        if tool_called:
            print(f"[INFO] Self-healing with: {tool_called}({tool_args_used})")
            try:
                tool_result = await call_mcp_tool(tool_called, tool_args_used)
                final = groq_client.chat.completions.create(
                    model=MODEL,
                    messages=[
                        {"role": "system", "content": "Summarise this DB result clearly. Highlight critical (out-of-stock) first, then low stock. Use specific names and numbers."},
                        {"role": "user",   "content": f"Question: {user_message}\n\nDB result:\n{tool_result}"},
                    ],
                    max_tokens=1024,
                )
                return {
                    "answer":      final.choices[0].message.content,
                    "tool_called": tool_called,
                    "tool_args":   tool_args_used,
                    "source":      "mcp+db",
                }
            except Exception as e2:
                print(f"[ERROR] Self-heal failed: {e2}")

        # Check if MCP server is unreachable
        if any(x in error_str.lower() for x in ["connect", "connection", "refused", "sse"]):
            return {
                "answer":      f"⚠️ Cannot reach MCP server at {MCP_SSE_URL}. Please start it: cd Grainger_MCP && python3 main.py",
                "tool_called": None,
                "tool_args":   None,
                "source":      "error",
            }

        return {
            "answer":      OUT_OF_SCOPE_MSG,
            "tool_called": None,
            "tool_args":   None,
            "source":      "out_of_scope",
        }


# ── App ───────────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    print("✅ grainger_poc DB ready.")
    print(f"🔗 MCP Server expected at: {MCP_SSE_URL}")
    print("   Start it with: cd Grainger_MCP && python3 main.py")
    yield

app = FastAPI(
    title="Grainger Inventory Intelligence",
    description="FastAPI + MCP SSE + Groq — AI-powered inventory Q&A",
    version="2.0.0",
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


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


# ── Routes ────────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    """Check FastAPI and MCP server connectivity."""
    mcp_status = "unknown"
    mcp_tools  = []
    try:
        async with sse_client(MCP_SSE_URL) as (read, write):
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
        "mcp_url":    MCP_SSE_URL,
        "mcp_tools":  mcp_tools,
        "model":      MODEL,
    }


@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, db: Session = Depends(get_db)):
    if not request.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty.")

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


@app.get("/warehouses")
def list_warehouses(db: Session = Depends(get_db)):
    return [w.to_dict() for w in db.query(Warehouse).filter_by(is_active=True).all()]


@app.get("/products")
def list_products(
    category: str | None = Query(None),
    search:   str | None = Query(None),
    limit:    int        = Query(50, le=200),
    db: Session = Depends(get_db),
):
    q = db.query(Product).filter_by(is_active=True)
    if category:
        q = q.filter(Product.category.ilike(f"%{category}%"))
    if search:
        q = q.filter(Product.name.ilike(f"%{search}%"))
    return [p.to_dict() for p in q.limit(limit).all()]


@app.get("/inventory")
def list_inventory(
    warehouse_id:   str | None = Query(None),
    low_stock_only: bool       = Query(False),
    limit:          int        = Query(50, le=500),
    db: Session = Depends(get_db),
):
    q = db.query(InventoryItem).options(
        joinedload(InventoryItem.product),
        joinedload(InventoryItem.warehouse),
    )
    if warehouse_id:
        q = q.filter(InventoryItem.warehouse_id == warehouse_id.upper())
    if low_stock_only:
        q = q.filter(InventoryItem.quantity_on_hand <= InventoryItem.reorder_point)
    return [i.to_dict() for i in q.limit(limit).all()]


@app.get("/query-logs")
def query_logs(limit: int = Query(20, le=100), db: Session = Depends(get_db)):
    logs = db.query(QueryLog).order_by(QueryLog.created_at.desc()).limit(limit).all()
    return [
        {
            "log_id":      l.log_id,
            "user_query":  l.user_query,
            "tool_called": l.tool_called,
            "tool_args":   json.loads(l.tool_args) if l.tool_args else None,
            "latency_ms":  l.latency_ms,
            "created_at":  l.created_at.isoformat() if l.created_at else None,
        }
        for l in logs
    ]


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)