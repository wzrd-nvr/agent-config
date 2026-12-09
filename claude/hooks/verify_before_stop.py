#!/usr/bin/env python3
"""Stop hook: blocks finishing when files changed after the last check ran in this turn.

Enforces the AGENTS.md rule "before reporting work complete, run the project's
checks". It blocks once per turn: when Claude Code is already continuing
because of a stop hook (`stop_hook_active`), it lets the stop through, so an
agent in a project without checks can say so instead of looping. Any input it
can't read lets the stop through.
"""
import json
import pathlib
import re
import sys

EDIT_TOOLS = {"Edit", "MultiEdit", "Write", "NotebookEdit"}
PROSE = {".md", ".mdx", ".txt", ".rst"}
CHECK = re.compile(
    r"\b(test|tests|pytest|unittest|jest|vitest|mocha|playwright|lint|eslint|biome|ruff|mypy|pyright"
    r"|tsc|typecheck|type-check|check|clippy|vet|build|make|shellcheck|prettier\s+--check)\b"
    r"|node\s+--test|\b(zsh|bash|sh)\s+-n\b"
)


def is_prompt(entry):
    if entry.get("type") != "user" or entry.get("isMeta"):
        return False
    content = entry.get("message", {}).get("content")
    if isinstance(content, str):
        return True
    return isinstance(content, list) and not any(part.get("type") == "tool_result" for part in content)


def tool_uses(entry):
    if entry.get("type") != "assistant":
        return []
    content = entry.get("message", {}).get("content")
    return [part for part in content if part.get("type") == "tool_use"] if isinstance(content, list) else []


def unchecked_edit(lines):
    """Path of an edited file with no check run after it in the current turn, or None."""
    last_edit = None
    for line in lines:
        entry = json.loads(line) if line.strip() else {}
        if is_prompt(entry):
            last_edit = None
        for use in tool_uses(entry):
            name, tool_input = use.get("name"), use.get("input", {})
            path = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
            if name in EDIT_TOOLS and pathlib.Path(path).suffix.lower() not in PROSE:
                last_edit = path
            elif name == "Bash" and CHECK.search(tool_input.get("command", "")):
                last_edit = None
    return last_edit


def main():
    try:
        payload = json.load(sys.stdin)
        if payload.get("stop_hook_active"):
            return 0
        lines = pathlib.Path(payload["transcript_path"]).read_text().splitlines()
        path = unchecked_edit(lines)
    except Exception:
        return 0
    if path:
        print(json.dumps({
            "decision": "block",
            "reason": (
                f"verify-before-stop: {path} changed after the last test, lint, or typecheck run in this turn. "
                f"Run the project's checks and quote the decisive output line. If this project has no "
                f"checks for that file, say so in your reply."
            ),
        }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
