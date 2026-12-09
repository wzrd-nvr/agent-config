"""Shared reading of Edit, MultiEdit and Write tool calls for the hooks in this folder."""
import json
import pathlib
import sys


def read_payload():
    try:
        return json.load(sys.stdin)
    except Exception:
        return {}


def edit_pairs(tool_input, read_existing=True):
    """(old text, new text) for each change the call makes. Write compares against the file on disk."""
    if "edits" in tool_input:
        return [(e.get("old_string", ""), e.get("new_string", "")) for e in tool_input["edits"]]
    if "content" in tool_input:
        path = pathlib.Path(tool_input.get("file_path", ""))
        old = path.read_text(errors="replace") if read_existing and path.is_file() else ""
        return [(old, tool_input["content"])]
    return [(tool_input.get("old_string", ""), tool_input.get("new_string", ""))]


def emit(event, **fields):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, **fields}}))
