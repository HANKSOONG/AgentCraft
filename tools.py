from pathlib import Path
from sandbox import run_in_docker, WORKSPACE

def read_file(path: str, *, workspace: Path = WORKSPACE) -> str:
    target = (workspace / path).resolve()

    if not target.is_relative_to(workspace):
        raise ValueError("Access outside workspace is denied.")

    return target.read_text(encoding="utf-8")

def list_files(path: str = ".", *, workspace: Path = WORKSPACE) -> list[str]:
    target = (workspace / path).resolve()

    if not target.is_relative_to(workspace):
        raise ValueError("Access outside workspace is denied.")

    return  sorted(item.name for item in target.iterdir())

def search(query: str, path: str = ".", *, workspace: Path = WORKSPACE) -> dict:
    target = (workspace / path).resolve()

    if not target.is_relative_to(workspace):
        raise ValueError("Access outside workspace is denied.")

    result = {
        "file_name": [],
        "content": {}
    }

    total = 0

    for file in target.rglob("*"):
        if not file.is_file():
            continue

        if not file.resolve().is_relative_to(workspace):
            continue

        relative_path = file.relative_to(workspace).as_posix()

        # Situation 1: File name search
        if query in file.name:
            result["file_name"].append(relative_path)

        # Limit content matches
        if total >= 20:
            continue

        # Situation 2: File content search
        try:
            text = file.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue

        for lineno, line in enumerate(text.splitlines(), start=1):
            if query in line:
                snippet = line.strip()

                result["content"].setdefault(relative_path, []).append({
                    "line": lineno,
                    "content": snippet
                })

                total += 1

                if total >= 20:
                    break

    return result

def approve_command(command: list[str], *, interactive: bool = True) -> bool:
    if not command or command[0] != "python":
        raise ValueError("Only Python commands are allowed.")

    if interactive:
        print(f"Requested command: {command}")
        approval = input("Allow execution? [y/N]: ")
        return approval.strip().lower() == "y"
    return True


def run_command(
    command: list[str], *, workspace: Path = WORKSPACE, interactive: bool = True
) -> dict:
    if not approve_command(command, interactive=interactive):
        return {"error": "Execution denied by user."}

    return run_in_docker(command, workspace=workspace)

def write_file(path: str, content: str, *, workspace: Path = WORKSPACE) -> str:
    target = (workspace / path).resolve()

    if not target.is_relative_to(workspace):
        raise ValueError("Access outside workspace is denied.")

    target.parent.mkdir(parents=True, exist_ok=True)

    target.write_text(content, encoding="utf-8")

    return f"Successfully wrote {path}"

def edit_file(
    path: str, old_content: str, new_content: str, *, workspace: Path = WORKSPACE
) -> str:
    target = (workspace / path).resolve()

    if not target.is_relative_to(workspace):
        raise ValueError("Access outside workspace is denied.")

    if not old_content:
        raise ValueError("Old content cannot be empty.")

    content = target.read_text(encoding="utf-8")
    matches = content.count(old_content)

    if matches == 0:
        raise ValueError("Old content not found in the file.")

    if matches > 1:
        raise ValueError("Old content found multiple times in the file.")

    updated_content = content.replace(old_content, new_content, 1)
    target.write_text(updated_content, encoding="utf-8")

    return f"Successfully edited {path}"

    


TOOLS = [
    {
        "type": "function",
        "name": "read_file",
        "description": "Read a file from the workspace.",
        "parameters": {
            "type": "object",
            "properties":{
                "path":{
                    "type": "string",
                    "description": "Relative path to the file."
                }
            },
            "required":["path"],
            "additionalProperties":False
        },
        "strict": True
    },
    {
    "type": "function",
    "name": "list_files",
    "description": "List files and directories in the workspace.",
    "parameters": {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Relative directory path. Use '.' for workspace root."
            }
        },
        "required": ["path"],
        "additionalProperties": False
    },
    "strict": True
},
    {
        "type": "function",
        "name": "search",
        "description": "Search the workspace for a substring in file names and file contents. Returns relative paths and matching lines with line numbers.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Substring to search for (case-sensitive)."
                },
                "path": {
                    "type": "string",
                    "description": "Relative directory to search in. Use '.' for workspace root."
                }
            },
            "required": ["query", "path"],
            "additionalProperties": False
        },
        "strict": True
    },
    {
    "type": "function",
    "name": "write_file",
    "description": (
        "Create or overwrite a file in the workspace. "
        "The content must contain the entire file."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Relative path to the file."
            },
            "content": {
                "type": "string",
                "description": "Complete content of the file."
            }
        },
        "required": ["path", "content"],
        "additionalProperties": False
    },
    "strict": True
},
    {
        "type": "function",
        "name": "run_command",
        "description": (
            "Execute a Python command in an isolated Docker container. "
            "The workspace is mounted as read-only. "
            "Returns stdout, stderr and the exit code."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "command": {
                    "type": "array",
                    "items": {
                        "type": "string"
                    },
                    "description": (
                        "Command arguments, e.g. "
                        "['python', 'example.py']."
                    )
                }
            },
            "required": ["command"],
            "additionalProperties": False
        },
        "strict": True
},
    {
        "type": "function",
        "name": "edit_file",
        "description": "Replace a unique occurrence of old content in a workspace file.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Relative path to the file."
                },
                "old_content": {
                    "type": "string",
                    "description": "Exact existing content to replace."
                },
                "new_content": {
                    "type": "string",
                    "description": "New content to insert."
                }
            },
            "required": ["path", "old_content", "new_content"],
            "additionalProperties": False
        },
        "strict": True
    }

         
]

TOOL_REGISTRY = {
    "read_file": read_file, "list_files" : list_files, "search": search, "write_file": write_file, "run_command": run_command, "edit_file": edit_file
}
