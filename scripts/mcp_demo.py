"""
MCP demo client: does what an AI assistant does with the complaint triage server.

1. Starts the MCP server as a separate process (over standard input/output)
2. Asks it which tools it offers
3. Calls list_categories
4. Calls classify_complaint on a few complaints (uses the Gemini API, about 1-2 calls each)

Run from the project folder:
    python scripts/mcp_demo.py
"""
import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

PROJECT_ROOT = Path(__file__).resolve().parent.parent

COMPLAINTS = [
    "माझं डिव्हाइस चालू होत नाहीये.",
    "Seeds ka payment UPI se kiya, paisa kat gaya par order confirm nahi hua",
    "hello",
]


def show(result) -> dict:
    return json.loads(result.content[0].text)


async def main() -> None:
    params = StdioServerParameters(command=sys.executable, args=["-m", "app.mcp_server"],
                                   cwd=str(PROJECT_ROOT))
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools = await session.list_tools()
            print("Tools offered by the server:")
            for tool in tools.tools:
                print(f"  - {tool.name}: {tool.description[:80]}...")

            categories = show(await session.call_tool("list_categories", {}))
            print("\nCategories:", ", ".join(c["name"] for c in categories["categories"]))

            for text in COMPLAINTS:
                data = show(await session.call_tool("classify_complaint", {"text": text}))
                print(f"\nComplaint: {text}")
                if "error" in data:
                    print(f"  error: {data['error']}")
                else:
                    print(f"  category: {data['primary_category']}  |  status: {data['status']}"
                          f"  |  confidence: {data['confidence']}  |  language: {data['detected_language']}")
                    print(f"  reply: {data['message']}")


if __name__ == "__main__":
    asyncio.run(main())
