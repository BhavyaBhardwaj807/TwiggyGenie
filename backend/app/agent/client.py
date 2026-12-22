import time
from contextlib import asynccontextmanager

import httpx
import jsonschema
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.core.runtime import Error, cfg

# Build the verified CA context once. Clients, bearer headers and sessions remain isolated.
_TLS = httpx.create_ssl_context(trust_env=False)

READ = {"search_restaurants", "get_menu", "view_cart", "track_order"}


@asynccontextmanager
async def connect(token):
    async with httpx.AsyncClient(
        headers={"Authorization": "Bearer " + token},
        verify=_TLS,
        timeout=12,
        trust_env=False,
        follow_redirects=False,
    ) as h:
        async with streamable_http_client(str(cfg.mcp_server_url), http_client=h) as (
            reader,
            writer,
            _,
        ):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                tools = {t.name: t for t in (await session.list_tools()).tools}
                yield session, tools


class Client:
    def __init__(self, token, stats, emit):
        self.token, self.stats, self.emit = token, stats, emit
        self.schemas = {}

    async def call(self, name, **args):
        for attempt in range(2 if name in READ else 1):
            if len(self.stats.tools) >= cfg.agent_max_tool_calls:
                raise Error("TOOL_LIMIT")
            trace = dict(name=name, success=False)
            self.stats.tools.append(trace)
            self.emit("tool_start", name=name)
            try:
                start = time.monotonic()
                async with connect(self.token) as (session, tools):
                    trace["init_ms"] = (time.monotonic() - start) * 1000
                    self.schemas = {
                        k: t.inputSchema for k, t in tools.items() if k in READ
                    }
                    tool = tools[name]
                    jsonschema.validate(args, tool.inputSchema)
                    start = time.monotonic()
                    response = await session.call_tool(name, args)
                    trace["execution_ms"] = (time.monotonic() - start) * 1000
                    data = response.structuredContent
                    if not response.isError:
                        jsonschema.validate(data, tool.outputSchema)
            except Exception:
                self.emit("tool_result", **trace)
                if name in READ and not attempt:
                    continue
                raise Error(
                    "MCP_UNAVAILABLE" if name in READ else "WRITE_OUTCOME_UNKNOWN"
                )
            trace["success"] = not response.isError
            self.emit("tool_result", **trace)
            if response.isError:
                code = (data or {}).get("code", "TOOL_FAILED")
                raise Error(
                    code
                    if isinstance(code, str) and code.isupper() and len(code) < 64
                    else "TOOL_FAILED"
                )
            return data
