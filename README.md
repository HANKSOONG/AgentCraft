# AgentCraft

AgentCraft is a lightweight Python coding agent that repairs code through multi-turn model interaction, file-editing tools, and Docker-based execution. It can inspect source files, locate defects, apply targeted edits, run tests, and use execution feedback to refine its solution.

The main experiment uses **Qwen3.5-9B through OpenRouter** (`qwen/qwen3.5-9b`) to measure how much tool calling and iterative repair improve a small model's coding performance. Both the single-call baseline and the agent use the same hosted model with reasoning mode disabled.

## Benchmark Results

Evaluated on all **164 Python code-repair tasks** from HumanEvalPack (HumanEvalFix).

| Metric | Qwen3.5-9B Baseline | Qwen3.5-9B Agent |
| --- | ---: | ---: |
| Tasks passed | 137 / 164 | **160 / 164** |
| Success rate | 83.54% | **97.56%** |
| Input tokens | 47,164 | 2,638,100 |
| Output tokens | 39,093 | 218,949 |
| Total tokens | 86,257 | 2,857,049 |
| Average model calls per task | 1.00 | 7.63 |
| Average tool calls per task | 0.00 | 6.66 |
| Batch wall-clock time (approx.) | 32.13 s | 119.39 s |

The agent improved the success rate by **14.02 percentage points**, with 33.12× the total token usage. It solved 25 of the 27 tasks that the baseline failed, while two baseline successes became agent failures. The two common failures were `Python_120` and `Python_163`.

All 164 agent tasks executed Python commands. In 23 tasks, the agent attempted a file edit or write after a command failure. This experiment provides evidence that tool-assisted iteration can improve code repair in a small model, while adding model calls and token consumption.

Wall-clock times are estimated from the first task workspace creation and final report write. Token totals come from the API usage recorded across model calls. Each task was attempted once, and the same original unit tests were used for both modes.

### Earlier GPT Experiment

| Model | Baseline | Agent |
| --- | ---: | ---: |
| `gpt-6-luna` | 163 / 164 (99.39%) | 162 / 164 (98.78%) |
| `qwen/qwen3.5-9b` | 137 / 164 (83.54%) | 160 / 164 (97.56%) |

## Dataset and Evaluation

The benchmark uses [HumanEvalPack](https://huggingface.co/datasets/bigcode/humanevalpack) (`bigcode/humanevalpack` on Hugging Face), specifically its `python` configuration and `test` split for HumanEvalFix code repair.

1. **Prepare the tasks.** Combine each task's `prompt` and `buggy_solution` into `solution.py`. Store the original unit tests outside the agent's workspace. [Preparation script](prepare_benchmark.py)
2. **Run the baseline.** Send the buggy solution and its documentation to the model in a single request without tools. Extract the returned Python source and save it for evaluation.
3. **Run the agent.** Give the model an isolated copy of the task workspace. It can list directories, search and read files, edit or create code, and execute Python commands. Tool results become part of the next model request. The benchmark allows up to 20 model calls per task. [Agent loop](agent.py) · [Tools](tools.py)
4. **Grade independently.** Combine the final solution with the original tests and run the resulting evaluation script inside a fresh Docker container. A task passes if the script exits successfully and prints the expected success marker. [Evaluator](benchmark.py)

### Baseline Output Formatting

Early Qwen3.5-9B responses sometimes included explanations and Markdown code fences around otherwise valid Python code. The baseline now accepts raw Python and extracts the last Python or unlabelled fenced code block when needed, using a fixed rule before running the tests. Regrading the original local-model responses recovered 33 tasks, increasing the baseline from 106/164 (64.63%) to 139/164 (84.76%) without additional model calls. The improved extractor was used for the OpenRouter benchmark.

## Docker Sandbox

File-editing tools operate on the host's per-task workspace. Python execution uses a temporary `python:3.12-slim` Docker container with the workspace mounted read-only at `/workspace`.

Each container has the following restrictions.

- External network access disabled.
- CPU quota of one core, 512 MiB of memory, and a 64-process/thread limit.
- Linux capabilities dropped and privilege escalation disabled.
- A 30-second execution timeout, with forced cleanup on timeout.

The environment preflight checks that Docker can run Python with the same mount configuration before model requests begin. [Sandbox implementation](sandbox.py)

## Getting Started

Requirements include Python 3.12 or newer, uv, a running Docker engine, and an OpenRouter API key.

Install the dependencies.

```bash
uv sync
```

Set `OPENROUTER_API_KEY` in the project root's `.env` file. The OpenRouter integration uses the Responses API at `https://openrouter.ai/api/v1`. [Model page](https://openrouter.ai/qwen/qwen3.5-9b)

### Run the Agent

```bash
uv run python main.py --openrouter --auto --name example "Inspect example.py and verify its behavior on empty input"
```

Place the source files in `workspace/`. Omit `--auto` to confirm each Python command manually.

### Reproduce the Benchmark

```bash
uv run python prepare_benchmark.py
uv run python benchmark.py --openrouter --check-only
uv run python benchmark.py --openrouter --baseline
uv run python benchmark.py --openrouter
```

The check-only command validates the environment without generating a model response. The final two commands run the baseline and agent experiments. The benchmark defaults to 20 concurrent tasks for hosted models. Use `--limit 5` for a small pilot and `--workers N` to adjust concurrency.

The project also supports a local Ollama model through `--ollama` and the configured OpenAI-compatible provider through the default mode.

## Project Structure and Outputs

| Path | Description |
| --- | --- |
| `llm.py` | Model and provider selection, including OpenRouter |
| `agent.py` | Multi-turn agent loop, tool dispatch, workspace isolation, and token tracking |
| `tools.py` | File operations and Python execution tools |
| `sandbox.py` | Docker-based execution and environment checks |
| `prepare_benchmark.py` | HumanEvalPack dataset preparation |
| `benchmark.py` | Baseline, parallel agent evaluation, code extraction, and result aggregation |
| `benchmarks/humanevalfix/Python_<id>/` | Original buggy solution and independent tests |
| `runs/<run-id>/workspace/solution.py` | Model's repaired code |
| `runs/<run-id>/evaluation/evaluate.py` | Independent evaluation script |
| `runs/<run-id>/metrics.json` | Per-task calls, tokens, and duration |
| `runs/<run-id>/conversation.json` | Full conversation, tool calls, results, and errors |
| `results_openrouter_baseline.json` | OpenRouter baseline results |
| `results_openrouter_parallel.json` | OpenRouter agent results |

Generated reports, task workspaces, and conversation logs are stored locally. The baseline's saved responses can be regraded without a new model request.

```bash
uv run python benchmark.py --regrade results_openrouter_baseline.json
```
