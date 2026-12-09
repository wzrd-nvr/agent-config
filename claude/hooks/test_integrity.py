#!/usr/bin/env python3
"""PreToolUse hook: asks before an edit skips a test or removes assertions from a test file.

Enforces the AGENTS.md rule "never edit or weaken a test to make it pass". It
asks rather than denies, because a real refactor can move or drop assertions.
"""
import re
import sys

from edits import edit_pairs, emit, read_payload

TEST_FILE = re.compile(
    r"(^|/)(tests?|__tests__|specs?)/"
    r"|[._-](test|spec)\.[a-z]+$"
    r"|(^|/)test_[^/]+\.py$"
    r"|_test\.(py|go)$"
)
SKIP = re.compile(
    r"\.(skip|only|todo)\(|\b(xit|xtest|xdescribe|fit|fdescribe)\("
    r"|@pytest\.mark\.(skip|skipif|xfail)\b|@unittest\.(skip|expectedFailure)\b|\bself\.skipTest\("
    r"|\bt\.Skip(Now|f)?\(|#\[ignore\]"
)
ASSERTION = re.compile(r"\bexpect\(|\bassert\w*\b|\.should\b|\bt\.(Error|Errorf|Fatal|Fatalf)\(")
COMMENT_LINE = re.compile(r"^\s*(#|//|/\*|\*)")


def assertions(text):
    return sum(len(ASSERTION.findall(line)) for line in text.splitlines() if not COMMENT_LINE.match(line))


def weakening(old, new):
    reasons = []
    if len(SKIP.findall(new)) > len(SKIP.findall(old)):
        reasons.append("adds a skip or focus marker")
    removed = assertions(old) - assertions(new)
    if removed > 0:
        reasons.append(f"removes {removed} assertion{'s' if removed > 1 else ''}")
    return reasons


def check(tool_input):
    path = tool_input.get("file_path", "")
    if not TEST_FILE.search(path):
        return None
    reasons = [r for old, new in edit_pairs(tool_input) for r in weakening(old, new)]
    if not reasons:
        return None
    return (
        f"test-integrity: this edit to {path} {' and '.join(dict.fromkeys(reasons))}. "
        f"If the code under test is wrong, fix the code. If the test itself is wrong, say why "
        f"and propose that change on its own."
    )


def main():
    reason = check(read_payload().get("tool_input", {}))
    if reason:
        emit("PreToolUse", permissionDecision="ask", permissionDecisionReason=reason)
    return 0


if __name__ == "__main__":
    sys.exit(main())
