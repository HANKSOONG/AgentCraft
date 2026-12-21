import asyncio
import json
import re
import shutil
from datetime import datetime
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from llm import LLM
from mcp_client import call_tool, create_client, get_llm_tools
from sandbox import WORKSPACE, check_sandbox

RUNS_DIR = WORKSPACE.parent / "runs"

class CodingAgent:

    def __init__(self, model=None, max_steps=20, *,
                 interactive=True, workspace=WORKSPACE, use_tools=True, ollama=False,
                 openrouter=False):
        self.llm = LLM(model=model, ollama=ollama, openrouter=openrouter)
        self.max_steps = max_steps
        self.interactive = interactive
        self.use_tools = use_tools
        self.workspace = Path(workspace).resolve()
        self.run_workspace = None
        self.metrics = {}

    def run(self, task, *, task_name="manual", sandbox_checked=False):
        if not self.workspace.is_dir():
            raise FileNotFoundError(f"Workspace directory missing: {self.workspace}")
        if not sandbox_checked:
            self.llm.check_model()
            check_sandbox(RUNS_DIR)
        name = re.sub(r"[^\w-]+", "_", task_name).strip("_")[:64] or "manual"
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        run_dir = RUNS_DIR / f"{name}_{timestamp}_{uuid4().hex[:8]}"
        self.run_workspace = run_dir / "workspace"
        conversation_path = run_dir / "conversation.json"
        messages = []
        conversation = {
            "task_name": task_name,
            "model": self.llm.model,
            "use_tools": self.use_tools,
            "messages": messages,
        }
        self.metrics = {
            "model": self.llm.model,
            "use_tools": self.use_tools,
            "workspace": str(self.run_workspace),
            "conversation_file": str(conversation_path),
            "steps": 0,
            "tool_calls": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "total_tokens": 0,
            "usage_missing_steps": 0,
        }
        start = perf_counter()
        shutil.copytree(self.workspace, self.run_workspace, symlinks=True)
        print(f"Run workspace: {self.run_workspace}")
        try:
            answer = asyncio.run(self._run(task, messages))
            conversation["status"] = "finished"
            conversation["final_answer"] = answer
            return answer
        except BaseException as exc:
            conversation["status"] = "error"
            conversation["error"] = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            self.metrics["duration_seconds"] = round(perf_counter() - start, 3)
            conversation_path.write_text(
                json.dumps(
                    conversation,
                    ensure_ascii=False,
                    indent=2,
                    default=lambda item: item.model_dump(mode="json", by_alias=True, exclude_none=True),
                ),
                encoding="utf-8",
            )
            (run_dir / "metrics.json").write_text(
                json.dumps(self.metrics, indent=2), encoding="utf-8"
            )

    async def _run(self, task, messages):
        if not self.use_tools:
            return await self._run_steps(task, messages, client=None, tools=[])

        async with create_client(self.run_workspace) as client:
            tools = await get_llm_tools(client)
            return await self._run_steps(task, messages, client, tools)

    async def _run_steps(self, task, messages, client, tools):
        instructions = (
            "You are a coding agent. "
            "Use tools when necessary. "
            "Do not read other files unless instructed to do so. "
            "After modifying code, always attempt to verify "
            "the changes by executing relevant tests. "
            "If verification fails, investigate and fix the issue "
            "before returning your final answer."
        )
        if not self.use_tools:
            instructions = (
                "You are a Python coding assistant. "
                "Return the complete corrected Python source code, including imports. "
                "Preserve the function signature. "
                "Return only the corrected file as raw Python or a single Python code block. "
                "Do not include explanations, examples, or alternative solutions."
            )
        messages.extend([
            {
                "role": "developer",
                "content": instructions
            },
            {
                "role": "user",
                "content": task
            }
        ])

        for step in range(self.max_steps):

            print(f"\n--- Step{step + 1} ---")

            response = self.llm.generate(
                messages,
                tools=tools
            )

            self.metrics["steps"] += 1
            usage = response.usage
            if usage is None:
                self.metrics["usage_missing_steps"] += 1
            else:
                self.metrics["input_tokens"] += usage.input_tokens
                self.metrics["output_tokens"] += usage.output_tokens
                self.metrics["total_tokens"] += usage.total_tokens

            messages.extend(response.output)

            if not self.use_tools:
                return response.output_text or "No final text returned."

            calls = [
                item for item in response.output
                if item.type == "function_call"
            ]

            if not calls:
                return response.output_text or "No final text returned."

            for call in calls:
                self.metrics["tool_calls"] += 1

                print(f"Calling: {call.name}")
                print(f"Arguments: {call.arguments}")

                try:
                    args = json.loads(call.arguments)
                    result = await call_tool(
                        client, call.name, args, interactive=self.interactive
                    )

                except Exception as e:
                    result = f"Error: {e}"

                print(f"Result: {result}")

                messages.append({
                    "type": "function_call_output",
                    "call_id": call.call_id,
                    "output": str(result)
                })

        return "Maximum steps reached."
