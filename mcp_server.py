import argparse
import asyncio
from pathlib import Path

from jsonschema import validate
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import CallToolResult, ListToolsResult, TextContent, Tool

from sandbox import WORKSPACE
from tools import TOOLS, TOOL_REGISTRY


def create_server(workspace: Path) -> Server:
    workspace = workspace.resolve()
    tools = {
        spec["name"]: Tool(
            name=spec["name"],
            description=spec["description"],
            input_schema=spec["parameters"],
            meta={"agentcraft/strict": spec["strict"]},
        )
        for spec in TOOLS
    }

    async def list_tools(ctx, params):
        return ListToolsResult(tools=list(tools.values()))

    async def call_tool(ctx, params):
        try:
            name = params.name
            args = params.arguments or {}
            validate(args, tools[name].input_schema)

            kwargs = {"workspace": workspace}
            if name == "run_command":
                # The client handles approval so stdin stays available for MCP.
                kwargs["interactive"] = False
            result = await asyncio.to_thread(
                TOOL_REGISTRY[name], **args, **kwargs
            )
            return CallToolResult(content=[TextContent(text=str(result))])
        except Exception as exc:
            return CallToolResult(
                is_error=True,
                content=[TextContent(text=f"Error: {exc}")],
            )

    return Server(
        "AgentCraft",
        on_list_tools=list_tools,
        on_call_tool=call_tool,
    )


async def main(workspace: Path):
    if not workspace.is_dir():
        raise FileNotFoundError(f"Workspace directory missing: {workspace}")
    server = create_server(workspace)
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream, write_stream, server.create_initialization_options()
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", type=Path, default=WORKSPACE)
    args = parser.parse_args()
    asyncio.run(main(args.workspace))
