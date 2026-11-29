"""Chapter 6: talk to the MCP server on its own, with no agent and no model.

docker compose exec fx_rates_mcp python -m fx_rates_mcp.try_it
Lists the tools, converts 100 GBP to EUR, then asks for a currency that does not exist.
"""
import asyncio
import json
import os
import time

from fastmcp import Client

URL = os.getenv("MCP_URL", "http://127.0.0.1:8090/mcp")


async def main() -> None:
    async with Client(URL) as client:
        tools = await client.list_tools()
        for t in tools:
            print(f"tool: {t.name}")
            print(f"  inputs: {', '.join(t.input_schema.get('properties', {}))}")
        for args in ({"currency_from": "GBP", "currency_to": "EUR", "amount": 100},
                     {"currency_from": "GBP", "currency_to": "XYZ", "amount": 100}):
            t0 = time.perf_counter()
            res = await client.call_tool("get_exchange_rate", args)
            ms = (time.perf_counter() - t0) * 1000
            print(f"call get_exchange_rate({json.dumps(args)}) in {ms:.0f} ms")
            print(f"  -> {json.dumps(res.structured_content or res.data)}")


if __name__ == "__main__":
    asyncio.run(main())
