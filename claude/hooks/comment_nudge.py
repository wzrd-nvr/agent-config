#!/usr/bin/env python3
"""PostToolUse hook: tells the agent when an edit added several comment lines.

Backs up the AGENTS.md comments rule. It informs rather than blocks, because
each project sets its own comment conventions; a hard ban belongs in that
project's lint.
"""
import pathlib
import re
import sys

from edits import edit_pairs, emit, read_payload

THRESHOLD = 3
HASH = re.compile(r"^\s*#(?!!)")
SLASH = re.compile(r"^\s*(//|/\*|\*(?!/))")
DASH = re.compile(r"^\s*--")
STYLES = {
    HASH: {".py", ".sh", ".zsh", ".bash", ".rb", ".yaml", ".yml", ".toml"},
    SLASH: {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go", ".rs", ".java", ".kt", ".swift", ".c", ".h", ".cpp", ".cs", ".css", ".scss"},
    DASH: {".sql", ".lua", ".hs"},
}
DIRECTIVE = re.compile(r"eslint-|@ts-|noqa|type:\s*ignore|prettier-ignore|biome-ignore|nolint|pragma|SPDX|-\*-|shellcheck")


def comment_lines(text, pattern):
    return sum(1 for line in text.splitlines() if pattern.match(line) and not DIRECTIVE.search(line))


def added_comments(tool_input):
    suffix = pathlib.Path(tool_input.get("file_path", "")).suffix.lower()
    pattern = next((p for p, suffixes in STYLES.items() if suffix in suffixes), None)
    if pattern is None:
        return 0
    pairs = edit_pairs(tool_input, read_existing=False)
    return sum(comment_lines(new, pattern) - comment_lines(old, pattern) for old, new in pairs)


def main():
    tool_input = read_payload().get("tool_input", {})
    added = added_comments(tool_input)
    if added > THRESHOLD:
        emit(
            "PostToolUse",
            additionalContext=(
                f"This edit added {added} comment lines to {tool_input.get('file_path')}. "
                f"The shared instructions allow a comment only where the code stays non-obvious after "
                f"better naming. A comment that justifies a workaround points at a root cause to fix, "
                f"and a comment that states a constraint can usually be a type, test, or lint rule."
            ),
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
