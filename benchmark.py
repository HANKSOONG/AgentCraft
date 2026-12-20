import argparse
import json
import shutil
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from time import perf_counter

from agent import CodingAgent, RUNS_DIR
from sandbox import check_sandbox, run_in_docker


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
    agent.run(
        "Find and fix the bug in solution.py. "
        "Preserve the function signature and verify your changes.",
        task_name=task_dir.name,
        sandbox_checked=sandbox_checked,
    )

    success = evaluate(task_dir, agent.run_workspace)

    return {
        "task_id": task_dir.name,
        "success": success,
        **agent.metrics
    }


# 3. Benchmark entry point
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-only", action="store_true", help="Check the environment and exit.")
    args = parser.parse_args()
    benchmark_dir = Path("benchmarks/humanevalfix")
    tasks = sorted(benchmark_dir.glob("Python_*"))
    report = Path("results_parallel.json")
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
        agents[task] = CodingAgent(workspace=workspace, interactive=False)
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

    with ThreadPoolExecutor(max_workers=20) as executor:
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
                    "error": str(e)
                }

            results.append(result)
            print(result)

            report.write_text(
                json.dumps(results, indent=4),
                encoding="utf-8"
            )

    passed = sum(r["success"] is True for r in results)

    print(f"Passed: {passed}/{len(results)}")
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
