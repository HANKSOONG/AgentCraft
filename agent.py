import json
import re
import shutil
from datetime import datetime
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from llm import LLM
from sandbox import WORKSPACE, check_sandbox
from tools import TOOLS, TOOL_REGISTRY

RUNS_DIR = WORKSPACE.parent / "runs"

class CodingAgent:

    def __init__(self, model="gpt-6-luna", max_steps=10, *,
                 interactive=True, workspace=WORKSPACE):
        self.llm = LLM(model=model)
        self.max_steps = max_steps
        self.interactive = interactive
        self.workspace = Path(workspace).resolve()
        self.run_workspace = None
        self.metrics = {}

    def run(self, task, *, task_name="manual", sandbox_checked=False):
        if not self.workspace.is_dir():
            raise FileNotFoundError(f"Workspace directory missing: {self.workspace}")
        if not sandbox_checked:
            check_sandbox(RUNS_DIR)
        name = re.sub(r"[^\w-]+", "_", task_name).strip("_")[:64] or "manual"
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        run_dir = RUNS_DIR / f"{name}_{timestamp}_{uuid4().hex[:8]}"
        self.run_workspace = run_dir / "workspace"
        self.metrics = {
            "model": self.llm.model,
            "workspace": str(self.run_workspace),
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
            return self._run(task)
        finally:
            self.metrics["duration_seconds"] = round(perf_counter() - start, 3)
            (run_dir / "metrics.json").write_text(
                json.dumps(self.metrics, indent=2), encoding="utf-8"
            )

    def _run(self, task):

        messages = [
            {
                "role": "developer",
                "content": ("You are a coding agent. "
                        "Use tools when necessary. "
                        "Do not read other files unless instructed to do so. "
                        "After modifying code, always attempt to verify "
                        "the changes by executing relevant tests. "
                        "If verification fails, investigate and fix the issue "
                        "before returning your final answer.")
            },
            {
                "role": "user",
                "content": task
            }
        ]

        for step in range(self.max_steps):

            print(f"\n--- Step{step + 1} ---")

            response = self.llm.generate(
                messages,
                tools=TOOLS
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

            calls = [
                item for item in response.output
                if item.type == "function_call"
            ]

            if not calls:
                return response.output_text or "No final text returned."

            for call in calls:
                self.metrics["tool_calls"] += 1

                print(f"Calling: {call.name}")
                print(f"Aruments:{call.arguments}")

                try:
                    args = json.loads(call.arguments)
                    function = TOOL_REGISTRY[call.name]
                    args["workspace"] = self.run_workspace
                    if call.name == "run_command":
                        args["interactive"] = self.interactive
                    result = function(**args)

                except Exception as e:
                    result = f"Error: {e}"

                print(f"Result: {result}")

                messages.append({
                    "type": "function_call_output",
                    "call_id": call.call_id,
                    "output": str(result)
                })

        return "Maximum steps reached."
