from datasets import load_dataset

dataset = load_dataset(
    "bigcode/humanevalpack",
    "python",
    split="test"
)

print(f"Total tasks: {len(dataset)}")
print(dataset[0].keys())

sample = dataset[0]

print(sample["prompt"] + sample["buggy_solution"])


from pathlib import Path

BENCHMARK_DIR = Path("benchmarks/humanevalfix")

for sample in dataset.select(range(164)):
    task_id = sample["task_id"].replace("/", "_")

    task_dir = BENCHMARK_DIR / task_id
    workspace = task_dir / "workspace"
    workspace.mkdir(parents=True, exist_ok=True)

    buggy_code = sample["prompt"] + sample["buggy_solution"]

    (workspace / "solution.py").write_text(
        buggy_code,
        encoding="utf-8"
    )

    (task_dir / "test.py").write_text(
        sample["test"],
        encoding="utf-8"
    )

    print(f"Prepared: {task_id}")