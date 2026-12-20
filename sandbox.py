import subprocess
from pathlib import Path
from uuid import uuid4

WORKSPACE = (Path(__file__).parent / "workspace").resolve()
IMAGE = "python:3.12-slim"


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