"""
services/llm.py — Groq LLM integration: tool schemas, system prompt, chat loop
"""

import json
import logging
import re

from groq import Groq

from grainger_poc.config import settings
from grainger_poc.services.mcp_client import call_mcp_tool

logger = logging.getLogger(__name__)

groq_client = Groq(api_key=settings.groq_api_key)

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


async def chat_with_tools(user_message: str) -> dict:
    """Full chat loop: Groq selects tool -> MCP executes -> Groq summarises."""
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user",   "content": user_message},
    ]
    tool_called    = None
    tool_args_used = None

    try:
        # Round 1 — Groq selects which tool to call
        response = groq_client.chat.completions.create(
            model=settings.model,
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

            logger.info("Groq -> selected tool: %s", tool_called)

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
                model=settings.model, messages=messages, max_tokens=1024,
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
        logger.warning("Chat error: %s", error_str[:150])

        # Try to self-heal malformed Groq tool calls
        tool_called, tool_args_used = parse_failed_generation(error_str)
        if tool_called:
            logger.info("Self-healing with: %s(%s)", tool_called, tool_args_used)
            try:
                tool_result = await call_mcp_tool(tool_called, tool_args_used)
                final = groq_client.chat.completions.create(
                    model=settings.model,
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
                logger.error("Self-heal failed: %s", e2)

        # Check if MCP server is unreachable
        if any(x in error_str.lower() for x in ["connect", "connection", "refused", "sse"]):
            return {
                "answer":      f"⚠️ Cannot reach MCP server at {settings.mcp_base_url}. Please start it: cd Grainger_MCP && python3 main.py",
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
