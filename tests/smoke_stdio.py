"""Smoke test: start the server over stdio with no device.json and check its tools.

Run from the repo root: python tests/smoke_stdio.py
"""
import asyncio, os, sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPECTED = {"tv_power", "tv_start", "tv_list_apps", "tv_open", "tv_remote",
            "tv_type_text", "tv_search", "tv_now_playing"}


async def main():
    server = StdioServerParameters(command=sys.executable,
                                   args=[os.path.join(ROOT, "atv_mcp_server.py"), "--stdio"])
    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            names = {t.name for t in (await session.list_tools()).tools}
            assert names == EXPECTED, f"unexpected tools: {sorted(names ^ EXPECTED)}"
            # Without device.json a call must fail with a clear message, not crash the server.
            result = await session.call_tool("tv_power", {"action": "status"})
            text = result.content[0].text
            assert "device.json" in text, text
    print(f"ok: {len(names)} tools")


asyncio.run(main())
