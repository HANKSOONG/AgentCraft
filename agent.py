import json

from llm import LLM
from tools import TOOLS, TOOL_REGISTRY

class CodingAgent:

    def __init__(self, model="gpt-6-luna", max_steps=10):
        self.llm = LLM(model=model)
        self.max_steps = max_steps

    def run(self, task):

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

            messages.extend(response.output)

            calls = [
                item for item in response.output
                if item.type == "function_call"
            ]

            if not calls:
                return response.output_text or "No final text returned."

            for call in calls:

                print(f"Calling: {call.name}")
                print(f"Aruments:{call.arguments}")

                try:
                    args = json.loads(call.arguments)
                    function = TOOL_REGISTRY[call.name]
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