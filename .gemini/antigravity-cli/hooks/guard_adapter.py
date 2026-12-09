"""Translate Antigravity's PreToolUse events for the shared command guard."""
import json
import os
import subprocess
import sys
from pathlib import Path


def main():
    event = json.load(sys.stdin)
    call = event["toolCall"]
    args = call.get("args") or {}
    path = args.get("Path", "")
    name = call["name"]
    if name == "run_command":
        tool, payload = "Bash", {"command": args["CommandLine"]}
    elif name == "read_file":
        tool, payload = "Read", {"file_path": path}
    elif name == "write_file":
        tool, payload = "Write", {"file_path": path, "content": args.get("Content", "")}
    elif name == "edit_file":
        raw_edits = args.get("Edits")
        if isinstance(raw_edits, list) and raw_edits:
            edits = [
                {
                    "old_string": e.get("Target", ""),
                    "new_string": e.get("Replacement", ""),
                }
                for e in raw_edits
                if isinstance(e, dict)
            ]
            tool, payload = "MultiEdit", {"file_path": path, "edits": edits}
        else:
            tool, payload = "Edit", {
                "file_path": path,
                "old_string": args.get("Target", ""),
                "new_string": args.get("Replacement", ""),
            }
    else:
        return {"decision": "allow"}

    translated = {"tool_name": tool, "tool_input": payload, "cwd": event.get("cwd")}
    env = os.environ.copy()
    env.pop("CODEX_HOME", None)
    env["CLAUDE_CONFIG_DIR"] = str(Path(__file__).parent.parent)
    result = subprocess.run(
        [sys.executable, "-I", str(Path(__file__).with_name("guard.py"))],
        input=json.dumps(translated), capture_output=True, text=True, env=env, timeout=8,
    )
    if result.returncode == 2:
        return {"decision": "deny", "reason": result.stderr.strip()}
    if result.returncode:
        return {"decision": "ask", "reason": "The shared command guard could not check this action."}
    return {"decision": "allow"}


if __name__ == "__main__":
    try:
        decision = main()
    except (OSError, KeyError, ValueError, TypeError, subprocess.TimeoutExpired):
        decision = {"decision": "ask", "reason": "The shared command guard could not read this action."}
    print(json.dumps(decision))
