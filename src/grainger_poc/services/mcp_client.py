"""
services/mcp_client.py — MCP SSE transport: call tools on the remote MCP server
"""

import json
import logging

from mcp.client.sse import sse_client
from mcp.client.session import ClientSession

from grainger_poc.config import settings

logger = logging.getLogger(__name__)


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

    logger.info("MCP -> %s(%s)", tool_name, clean)

    async with sse_client(settings.mcp_base_url) as (read, write):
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

    logger.info("MCP <- %d chars returned", len(output))
    return output
