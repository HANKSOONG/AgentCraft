import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

WORKSPACE = (Path(__file__).parent / "workspace").resolve()
IMAGE = "python:3.12-slim"


def check_sandbox(runs_dir: Path) -> None:
    """Verify host writes and the same Docker mount and Python used by tasks."""
    if sys.version_info < (3, 12):
        raise RuntimeError("AgentCraft requires Python 3.12 or newer.")
    try:
        runs_dir.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix="preflight_", dir=runs_dir) as tmp:
            probe = Path(tmp) / "probe.py"
            probe.write_text("print('sandbox ready')\n", encoding="utf-8")
            result = run_in_docker(["python", probe.name], workspace=probe.parent)
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"Sandbox preflight failed: {exc}") from exc

    if result.get("returncode") != 0 or result.get("stdout", "").strip() != "sandbox ready":
        detail = result.get("error") or result.get("stderr") or "No response from probe.py"
        raise RuntimeError(f"Docker preflight failed ({IMAGE}): {detail.strip()}")


def run_in_docker(command: list[str], workspace: Path = WORKSPACE) -> dict:
    name = f"agentcraft-{uuid4().hex}"

    docker_command = [
        "docker", "run",
        "--rm",
        "--name", name,
        "--network", "none",
        "--memory", "512m",
        "--cpus", "1",
        "--pids-limit", "64",
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        "--mount",
        f"type=bind,source={workspace.resolve()},target=/workspace,readonly",
        "-w", "/workspace",
        IMAGE,
        *command
    ]

    try:
        result = subprocess.run(
            docker_command,
            capture_output=True,
            text=True,
            timeout=30
        )

        return {
            "stdout": result.stdout,
            "stderr": result.stderr,
            "returncode": result.returncode
        }

    except subprocess.TimeoutExpired:
        subprocess.run(
            ["docker", "rm", "-f", name],
            capture_output=True,
            timeout=10
        )
        return {"error": "Execution timed out."}


if __name__ == "__main__":
    result = run_in_docker([
        "python",
        "-c",
        "import time; time.sleep(60)"
    ])

    print(result)
