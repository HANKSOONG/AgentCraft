import asyncio
import json
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters
from llm import LLM
from sandbox import WORKSPACE
from tools import approve_command


def create_client(workspace=WORKSPACE):
    server = StdioServerParameters(
        command=sys.executable,
        args=[
            str(Path(__file__).resolve().with_name("mcp_server.py")),
            "--workspace", str(Path(workspace).resolve()),
        ],
    )
    return Client(server)


async def call_tool(client, name, args, *, interactive=True):
    if name == "run_command" and not approve_command(
        args["command"], interactive=interactive
    ):
        return str({"error": "Execution denied by user."})

    result = await client.call_tool(name, args)
    return "\n".join(item.text for item in result.content if item.type == "text")


async def main():
    async with create_client() as client:
        tools = await get_llm_tools(client)

        llm = LLM(openrouter=True)

        messages = [
            {
                "role": "user",
                "content": (
                    "Read example.py using read_file "
                    "and explain what the code does."
                )
            }
        ]

        response = llm.generate(
            messages,
            tools=tools
        )

        print(response.output)

        messages.extend(response.output)

        calls = [
            call for call in response.output
            if call.type == "function_call"
        ]

        for call in calls:
            args = json.loads(call.arguments)

            output = await call_tool(
                client,
                call.name,
                args
            )

            print(output)

            messages.append({
                "type": "function_call_output",
                "call_id": call.call_id,
                "output": output
            })

        if calls:
            response = llm.generate(messages)

        print("\nFinal answer:")
        print(response.output_text)

async def get_llm_tools(client):
    result = await client.list_tools()

    return [
        {
            "type": "function",
            "name": tool.name,
            "description": tool.description or "",
            "parameters": tool.input_schema,
            "strict": (tool.meta or {}).get("agentcraft/strict", False),
        }
        for tool in result.tools
    ]

if __name__ == "__main__":
    asyncio.run(main())
