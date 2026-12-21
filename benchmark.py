import argparse
import ast
import json
import re
import shutil
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from time import perf_counter

from agent import CodingAgent, RUNS_DIR
from sandbox import check_sandbox, run_in_docker


def extract_baseline_code(answer):
    """Extract the submitted file using the same rule for every model."""
    code = answer.strip()
    try:
        ast.parse(code)
        return code
    except SyntaxError:
        pass

    blocks = re.findall(
        r"^[ \t]*```([^`\r\n]*)\r?\n(.*?)^[ \t]*```[ \t]*\r?$",
        code,
        flags=re.MULTILINE | re.DOTALL,
    )
    python_blocks = [
        body for language, body in blocks
        if language.strip().lower() in ("python", "py", "")
    ]
    return python_blocks[-1].rstrip() if python_blocks else code


# 1. Individual task evaluation function
def evaluate(task_dir, run_workspace):
    solution = run_workspace / "solution.py"
    test = task_dir / "test.py"

    eval_dir = run_workspace.parent / "evaluation"
    eval_dir.mkdir(exist_ok=True)

    code = (
        solution.read_text(encoding="utf-8")
        + "\n\n"
        + test.read_text(encoding="utf-8")
        + '\nprint("BENCHMARK_PASSED")\n'
    )

    (eval_dir / "evaluate.py").write_text(
        code, encoding="utf-8"
    )

    result = run_in_docker(
        ["python", "evaluate.py"],
        workspace=eval_dir
    )

    if result.get("returncode") == 125:
        raise RuntimeError(f"Docker could not start the evaluator: {result.get('stderr', '').strip()}")
    return (
        result.get("returncode") == 0
        and "BENCHMARK_PASSED" in result.get("stdout", "")
    )


# 2. execute a single benchmark task
def run_task(task_dir, agent=None, *, sandbox_checked=False):
    if agent is None:
        agent = CodingAgent(workspace=task_dir / "workspace", interactive=False)
    prompt = (
        "Find and fix the bug in solution.py. "
        "Preserve the function signature and verify your changes."
    )
    task_name = task_dir.name
    if agent.llm.ollama:
        task_name += "_ollama"
    elif agent.llm.openrouter:
        task_name += "_openrouter"
    if not agent.use_tools:
        original = (task_dir / "workspace" / "solution.py").read_text(encoding="utf-8")
        prompt = (
            "Find and fix the bug in the following Python source code. "
            "Preserve the function signature. Return the complete corrected file.\n\n"
            + original
        )
        task_name += "_baseline"

    answer = agent.run(
        prompt,
        task_name=task_name,
        sandbox_checked=sandbox_checked,
    )

    if not agent.use_tools:
        code = extract_baseline_code(answer)
        (agent.run_workspace / "solution.py").write_text(code + "\n", encoding="utf-8")

    success = evaluate(task_dir, agent.run_workspace)

    return {
        "task_id": task_dir.name,
        "success": success,
        **agent.metrics
    }


def regrade_baseline(report, workers=3):
    """Re-evaluate saved answers when the extraction rule changes."""
    rows = json.loads(report.read_text(encoding="utf-8"))
    if not rows or any(row.get("use_tools") is not False for row in rows):
        raise ValueError("Regrading requires a saved baseline report.")

    check_sandbox(RUNS_DIR)

    def regrade(row):
        workspace = Path(row["workspace"])
        conversation = json.loads(Path(row["conversation_file"]).read_text(encoding="utf-8"))
        code = extract_baseline_code(conversation["final_answer"]) + "\n"
        original_code = (workspace / "solution.py").read_text(encoding="utf-8")
        result = {**row, "original_success": row["success"]}
        if code == original_code:
            return result

        updated_workspace = workspace.parent / "regrade" / "workspace"
        updated_workspace.mkdir(parents=True, exist_ok=True)
        (updated_workspace / "solution.py").write_text(code, encoding="utf-8")
        result["original_workspace"] = str(workspace)
        result["workspace"] = str(updated_workspace)
        task_dir = Path("benchmarks/humanevalfix") / row["task_id"]
        result["success"] = evaluate(task_dir, updated_workspace)
        return result

    with ThreadPoolExecutor(max_workers=workers) as executor:
        results = list(executor.map(regrade, rows))
    output = report.with_name(report.stem + "_regraded.json")
    output.write_text(json.dumps(results, indent=4), encoding="utf-8")
    passed = sum(row["success"] is True for row in results)
    print(f"Passed: {passed}/{len(results)} ({passed / len(results):.2%})")
    print(f"Saved regraded results: {output}")


# 3. Benchmark entry point
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-only", action="store_true", help="Check the environment and exit.")
    parser.add_argument("--baseline", action="store_true", help="Repair each task in one model call without tools.")
    provider = parser.add_mutually_exclusive_group()
    provider.add_argument("--ollama", action="store_true", help="Use the local qwen3.5:9b model.")
    provider.add_argument("--openrouter", action="store_true", help="Use Qwen3.5-9B through OpenRouter.")
    parser.add_argument("--workers", type=int, help="Maximum concurrent tasks.")
    parser.add_argument("--limit", type=int, help="Run only the first N tasks.")
    parser.add_argument("--regrade", type=Path, help="Regrade a saved baseline report without model requests.")
    args = parser.parse_args()
    if args.workers is not None and args.workers < 1:
        parser.error("--workers must be at least 1")
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be at least 1")
    if args.regrade:
        regrade_baseline(args.regrade, workers=args.workers or 3)
        return
    workers = args.workers if args.workers is not None else (1 if args.ollama else 20)
    benchmark_dir = Path("benchmarks/humanevalfix")
    tasks = sorted(benchmark_dir.glob("Python_*"))
    if args.limit is not None:
        tasks = sorted(tasks, key=lambda task: int(task.name.split("_")[1]))[:args.limit]
    mode = "baseline" if args.baseline else "parallel"
    prefix = "results_ollama" if args.ollama else "results"
    if args.openrouter:
        prefix = "results_openrouter"
    suffix = f"_{len(tasks)}" if args.limit is not None else ""
    report = Path(f"{prefix}_{mode}{suffix}.json")
    if not tasks:
        raise SystemExit(f"No prepared tasks in {benchmark_dir}. Run prepare_benchmark.py first.")
    agents = {}
    for task in tasks:
        workspace = task / "workspace"
        for path in (workspace / "solution.py", task / "test.py"):
            source = path.read_text(encoding="utf-8")
            if not source.strip():
                raise ValueError(f"Empty benchmark file: {path}")
            if path.name == "test.py":
                compile(source, str(path), "exec")
        agents[task] = CodingAgent(
            workspace=workspace,
            interactive=False,
            use_tools=not args.baseline,
            ollama=args.ollama,
            openrouter=args.openrouter,
        )
    agents[tasks[0]].llm.check_model()
    if report.exists():
        with report.open("r+b"):
            pass
    else:
        with NamedTemporaryFile(dir=report.parent):
            pass
    check_sandbox(RUNS_DIR)
    print(f"Preflight passed for {len(tasks)} tasks.")
    if args.check_only:
        return
    results = []
    start = perf_counter()

    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {
            executor.submit(run_task, task, agents[task], sandbox_checked=True): task
            for task in tasks
        }

        for future in as_completed(futures):
            task = futures[future]

            try:
                result = future.result()
            except Exception as e:
                result = {
                    "task_id": task.name,
                    "success": None,
                    "error": str(e),
                    **agents[task].metrics,
                }

            results.append(result)
            print(result)

            report.write_text(
                json.dumps(results, indent=4),
                encoding="utf-8"
            )

    passed = sum(r["success"] is True for r in results)

    print(f"Passed: {passed}/{len(results)}")
    print(f"Success rate: {passed / len(results):.2%}")
    print(f"Wall time: {perf_counter() - start:.2f}s")



def test_evaluator():
    benchmark_dir = Path("benchmarks/humanevalfix")

    for i in range(5):
        task_dir = benchmark_dir / f"Python_{i}"

        with TemporaryDirectory() as tmp:
            workspace = Path(tmp) / "workspace"
            shutil.copytree(task_dir / "workspace", workspace)

            success = evaluate(task_dir, workspace)

            print(f"Python_{i}: {success}")

if __name__ == "__main__":
    main()
