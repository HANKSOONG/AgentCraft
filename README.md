# AgentCraft

AgentCraft is a lightweight command-line coding agent built in Python. Given a repair task, it can search project files, read source code, make targeted edits, and run Python tests inside Docker. Tool outputs are fed back into the model, allowing it to investigate failures and iteratively improve its solution. Each task runs in an isolated copy of the original workspace.

## Benchmark Results

AgentCraft successfully repaired **162 out of 164 Python tasks (98.78%)** from BigCode's HumanEvalPack. Each task was attempted once and graded using the tests provided by the dataset.

| Metric | Result |
| --- | ---: |
| Model | `gpt-6-luna` |
| Tasks passed | **162 / 164** |
| Success rate | **98.78%** |
| Failed tasks | `Python_93`, `Python_116` |
| Total wall-clock time | 110.92 seconds |
| Total tokens (input + output) | 706,142 |
| Maximum concurrent tasks | 20 |
| Maximum model calls per task | 10 |

Pass counts and token usage were obtained from the 164 task-level records. Wall-clock time was recorded from the terminal output and excludes the initial environment preflight checks.

[Full benchmark results](results_parallel.json) · [Evaluation script](benchmark.py)

## Dataset and Evaluation

The benchmark uses the [HumanEvalPack dataset](https://huggingface.co/datasets/bigcode/humanevalpack) (`bigcode/humanevalpack` on Hugging Face), specifically the `python` configuration and `test` split for HumanEvalFix code repair tasks.

1. **Task preparation.** Combine each task's `prompt` (function signature and description) with its `buggy_solution` to create `solution.py`. Store the original `test` outside the agent's workspace for independent evaluation. [Preparation script](prepare_benchmark.py)
2. **Autonomous repair.** Give the agent a copy of the task workspace. It can list directories, search and read files, replace specific code blocks, create new files, and execute Python commands. Standard output, standard error, and exit codes guide subsequent repair attempts. [Agent loop](agent.py) · [Tools](tools.py)
3. **Independent evaluation.** Combine the agent's final `solution.py` with the original benchmark tests into `evaluate.py` and execute it in a fresh Docker container. A task passes when the script exits successfully and prints the expected success marker. [Evaluator](benchmark.py)

## Docker Sandbox

File-editing tools operate on the task's isolated workspace on the host. For code execution, AgentCraft starts a temporary container using the `python:3.12-slim` image and mounts the workspace as read-only at `/workspace`. This allows the container to execute updated code while preventing writes to the mounted workspace.

Each container runs with the following restrictions.

- External network access disabled.
- CPU quota of one core and a memory limit of 512 MiB.
- Maximum of 64 processes or threads.
- Linux capabilities dropped and privilege escalation disabled.
- A 30-second execution timeout, with forced container cleanup on timeout.

Before evaluation starts, a preflight check runs a Python script using the same Docker image and mount configuration to verify that the execution environment is available.

[Sandbox implementation](sandbox.py)

## Getting Started

Requirements

- Python 3.12 or newer
- uv
- A running Docker engine
- An API key and a model that supports the Responses API and function calling

Install the project dependencies.

```bash
uv sync
```

Configure `OPENAI_API_KEY` in a `.env` file at the project root. If using a compatible API provider, configure `OPENAI_BASE_URL` as well. The model used by the agent is configured in [agent.py](agent.py) and [main.py](main.py).

### Run the Agent

Place the files you want to work on in `workspace/`, then run the following command.

```bash
uv run python main.py --name example "Inspect the function in example.py and verify its behavior on empty input"
```

By default, the agent asks for confirmation before executing Python commands. Add `--auto` to enable unattended execution inside the sandbox.

### Run the Benchmark

```bash
uv run python prepare_benchmark.py
uv run python benchmark.py --check-only
uv run python benchmark.py
```

The first command prepares the HumanEvalFix tasks. The second checks the local API configuration, task files, output paths, and Docker environment without making a model request. The final command runs the parallel benchmark and saves the task-level results.

## Project Structure and Outputs

| Path | Description |
| --- | --- |
| `agent.py` | Multi-step agent loop, tool dispatch, workspace isolation, and token tracking |
| `llm.py` | OpenAI Responses API integration |
| `tools.py` | File operations and Python execution tools |
| `sandbox.py` | Docker-based execution and environment checks |
| `prepare_benchmark.py` | HumanEvalPack dataset preparation |
| `benchmark.py` | Parallel task execution, independent evaluation, and result aggregation |
| `benchmarks/humanevalfix/Python_<id>/` | Original buggy solution and independent tests |
| `runs/<run-id>/workspace/solution.py` | Agent's repaired code for a benchmark task |
| `runs/<run-id>/evaluation/evaluate.py` | Evaluation script executed inside Docker |
| `runs/<run-id>/metrics.json` | Model calls, tool calls, token usage, and per-task duration |
| `results_parallel.json` | Results of the latest benchmark, including each task's run directory |
