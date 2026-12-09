#!/usr/bin/env python3
"""Run with: python3 ~/agent-config/claude/hooks/test_hooks.py"""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

HOOKS = pathlib.Path(__file__).parent
sys.path.insert(0, str(HOOKS))
import comment_nudge  # noqa: E402
import test_integrity  # noqa: E402
import verify_before_stop  # noqa: E402


def run_hook(script, payload):
    result = subprocess.run(
        [sys.executable, str(HOOKS / script)], input=json.dumps(payload), capture_output=True, text=True, check=True
    )
    return json.loads(result.stdout) if result.stdout.strip() else None


def edit(path, old, new):
    return {"file_path": path, "old_string": old, "new_string": new}


class TestIntegrity(unittest.TestCase):
    weakening = [
        edit("src/cart.test.ts", "it('totals', () => {", "it.skip('totals', () => {"),
        edit("tests/test_cart.py", "def test_total(self):", "@unittest.skip('flaky')\n    def test_total(self):"),
        edit("tests/test_cart.py", "assert total == 3\n    assert tax == 1", "assert total == 3"),
        edit("pkg/cart_test.go", "if got != 3 { t.Fatalf(\"got %d\", got) }", ""),
        edit("src/__tests__/cart.tsx", "expect(total).toBe(3);", "// expect(total).toBe(3);"),
        {"file_path": "tests/test_new.py", "edits": [{"old_string": "def test_a():", "new_string": "@pytest.mark.skip\ndef test_a():"}]},
    ]
    allowed = [
        edit("src/cart.ts", "expect(", ""),
        edit("tests/test_cart.py", "assert total == 3", "assert total == 3\n    assert tax == 1"),
        edit("src/cart.test.ts", "expect(total).toBe(3)", "expect(total).toBe(4)"),
        {"file_path": "tests/test_new.py", "content": "def test_a():\n    assert 1 + 1 == 2\n"},
    ]

    def test_weakening_edits_ask(self):
        for tool_input in self.weakening:
            with self.subTest(tool_input=tool_input):
                self.assertIsNotNone(test_integrity.check(tool_input))

    def test_other_edits_pass(self):
        for tool_input in self.allowed:
            with self.subTest(tool_input=tool_input):
                self.assertIsNone(test_integrity.check(tool_input))

    def test_write_compares_against_the_file_on_disk(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp, "tests", "test_x.py")
            path.parent.mkdir()
            path.write_text("def test_a():\n    assert f() == 1\n")
            self.assertIsNotNone(test_integrity.check({"file_path": str(path), "content": "def test_a():\n    f()\n"}))

    def test_hook_asks_with_the_reason(self):
        out = run_hook("test_integrity.py", {"tool_name": "Edit", "tool_input": self.weakening[0]})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "ask")
        self.assertIn("fix the code", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_unreadable_input_passes(self):
        result = subprocess.run([sys.executable, str(HOOKS / "test_integrity.py")], input="not json", capture_output=True, text=True)
        self.assertEqual((result.returncode, result.stdout), (0, ""))


class CommentNudge(unittest.TestCase):
    def test_counts_added_comment_lines_by_language(self):
        four_hash = "# a\n# b\n# c\n# d\nx = 1\n"
        self.assertEqual(comment_nudge.added_comments(edit("a.py", "", four_hash)), 4)
        self.assertEqual(comment_nudge.added_comments(edit("a.ts", "// a", "// a\n// b\n/* c\n * d\n */")), 3)
        self.assertEqual(comment_nudge.added_comments(edit("a.md", "", four_hash)), 0)

    def test_ignores_shebangs_and_tool_directives(self):
        text = "#!/usr/bin/env python3\n# noqa: E402\n# type: ignore\n# pragma: no cover\n# shellcheck disable=SC2086\n"
        self.assertEqual(comment_nudge.added_comments(edit("a.py", "", text)), 0)

    def test_hook_adds_context_only_past_the_threshold(self):
        many = {"tool_name": "Edit", "tool_input": edit("a.py", "", "# a\n# b\n# c\n# d\n")}
        few = {"tool_name": "Edit", "tool_input": edit("a.py", "", "# a\n# b\n# c\n")}
        self.assertIn("4 comment lines", run_hook("comment_nudge.py", many)["hookSpecificOutput"]["additionalContext"])
        self.assertIsNone(run_hook("comment_nudge.py", few))


def prompt(text):
    return {"type": "user", "message": {"role": "user", "content": text}}


def tool_use(name, **tool_input):
    return {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "tool_use", "name": name, "input": tool_input}]}}


def tool_result():
    return {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "content": "ok"}]}}


def transcript(*entries):
    return [json.dumps(e) for e in entries]


class VerifyBeforeStop(unittest.TestCase):
    def test_edit_without_a_later_check_blocks(self):
        lines = transcript(prompt("fix it"), tool_use("Bash", command="npm test"), tool_result(), tool_use("Edit", file_path="src/a.ts"))
        self.assertEqual(verify_before_stop.unchecked_edit(lines), "src/a.ts")

    def test_check_after_the_edit_passes(self):
        for command in ("npm test", "pytest -q", "npx tsc --noEmit", "cargo clippy", "node --test", "zsh -n link.sh", "make"):
            with self.subTest(command=command):
                lines = transcript(prompt("fix it"), tool_use("Write", file_path="a.py"), tool_result(), tool_use("Bash", command=command))
                self.assertIsNone(verify_before_stop.unchecked_edit(lines))

    def test_non_check_commands_do_not_count(self):
        lines = transcript(prompt("x"), tool_use("Edit", file_path="a.py"), tool_use("Bash", command="git checkout -b fix"))
        self.assertEqual(verify_before_stop.unchecked_edit(lines), "a.py")

    def test_prose_edits_and_earlier_turns_are_ignored(self):
        self.assertIsNone(verify_before_stop.unchecked_edit(transcript(prompt("x"), tool_use("Edit", file_path="README.md"))))
        lines = transcript(prompt("x"), tool_use("Edit", file_path="a.py"), prompt("thanks, now explain it"))
        self.assertIsNone(verify_before_stop.unchecked_edit(lines))

    def test_hook_blocks_once_then_lets_the_stop_through(self):
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
            f.write("\n".join(transcript(prompt("x"), tool_use("Edit", file_path="a.py"))))
        out = run_hook("verify_before_stop.py", {"transcript_path": f.name, "stop_hook_active": False})
        self.assertEqual(out["decision"], "block")
        self.assertIsNone(run_hook("verify_before_stop.py", {"transcript_path": f.name, "stop_hook_active": True}))
        pathlib.Path(f.name).unlink()

    def test_missing_transcript_lets_the_stop_through(self):
        self.assertIsNone(run_hook("verify_before_stop.py", {"transcript_path": "/nonexistent.jsonl"}))


if __name__ == "__main__":
    unittest.main()
