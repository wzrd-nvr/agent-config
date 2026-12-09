#!/usr/bin/env python3
"""Run with: python3 ~/agent-config/claude/hooks/test_guard.py"""
import importlib.util
import io
import json
import pathlib
import re
import subprocess
import sys
import time
import unittest

GUARD = pathlib.Path(__file__).with_name("guard.py")
spec = importlib.util.spec_from_file_location("guard", GUARD)
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


def decision(command):
    verdict = guard.decide(command)
    return verdict[0] if verdict else "allow"


class Deny(unittest.TestCase):
    cases = [
        "rm -rf build",
        "rm -fr build",
        "rm -r -f build",
        "rm --recursive --force build",
        "sudo rm -Rf /var/data",
        "find . -name '*.log' | xargs rm -rf",
        "find . -type f -exec rm -rf {} +",
        "find . -name '*.tmp' -delete",
        "git push --force origin main",
        "git push -f origin main",
        "git push -fu origin main",
        "git push origin +main",
        "git push --mirror backup",
        "git reset --hard HEAD~3",
        "git clean -fdx",
        'psql -c "DELETE FROM users"',
        'psql -c "drop table users"',
        "kubectl delete pod web-1",
        "terraform destroy",
        "docker system prune -af",
        "dd if=/dev/zero of=/dev/disk2",
        "cat image > /dev/disk2",
    ]

    def test_destructive_commands_are_denied(self):
        for command in self.cases:
            with self.subTest(command=command):
                self.assertEqual(decision(command), "deny")


class InspectionShortcutBypass(unittest.TestCase):
    cases = [
        "echo $(rm -rf ~/project)",
        "echo `rm -rf ~/project`",
        "ls\nrm -rf ~/project",
        'cat "$(rm -rf ~/project)"',
        "grep foo x && rm -r -f ~/project",
    ]

    def test_read_only_head_does_not_hide_destruction(self):
        for command in self.cases:
            with self.subTest(command=command):
                self.assertEqual(decision(command), "deny")

    def test_read_only_head_does_not_hide_production_commands(self):
        for command in ["echo $(vercel deploy --prod)", "grep foo x && vercel deploy --prod"]:
            with self.subTest(command=command):
                self.assertEqual(decision(command), "ask")


class MessageBodyBypass(unittest.TestCase):
    def test_substitution_inside_double_quoted_message_is_checked(self):
        for command in [
            'git commit -m "$(rm -rf ~/project)"',
            'git commit -m "`rm -rf ~/project`"',
            'gh pr create --title x --body "$(psql -c \'DELETE FROM users\')"',
        ]:
            with self.subTest(command=command):
                self.assertEqual(decision(command), "deny")

    def test_quote_confusion_does_not_hide_a_command(self):
        command = "echo \"it's -m 'x\" ; rm -rf ~/project ; echo \"'\""
        self.assertEqual(decision(command), "deny")


class SecondReviewBypass(unittest.TestCase):
    cases = [
        "sh -c 'rm -rf x'",
        'bash -c "git push -f origin main"',
        "ssh host 'rm -rf /srv/data'",
        "timeout 5 sh -c 'psql -c \"DELETE FROM users\"'",
        "ls # note\nrm -rf x",
        "ls \\\n; rm -rf x",
        "r\\\nm -rf x",
        "rm --rec --forc x",
        "git push --mir backup",
        "$'\\x72m' -rf x",
    ]

    def test_nested_and_disguised_destruction_is_denied(self):
        for command in self.cases:
            with self.subTest(command=command):
                self.assertEqual(decision(command), "deny")

    def test_message_flag_on_other_commands_does_not_hide_production_flag(self):
        self.assertEqual(decision("vercel deploy -m --prod"), "ask")

    def test_nested_production_command_asks(self):
        self.assertEqual(decision("sh -c 'vercel deploy --prod'"), "ask")

    def test_quoted_search_pattern_is_still_inspection(self):
        self.assertEqual(decision('grep "deploy --prod" src'), "allow")


class ThirdReviewBypass(unittest.TestCase):
    def test_stray_git_token_does_not_enable_message_exemption(self):
        self.assertEqual(decision("rm -m -rf x git"), "deny")
        self.assertEqual(decision("vercel deploy -m --prod git"), "ask")

    def test_message_flag_before_subcommand_is_not_exempt(self):
        self.assertEqual(decision("git -m 'rm -rf x' status"), "deny")

    def test_ansi_c_escapes_decode_like_bash(self):
        for command in [
            "$'\\u72m' -rf x",
            "$'\\x72\\x6d' -rf x",
            "$'\\162\\155' -rf x",
            "$'r\\x6D' -rf x",
            "r$'\\U6d' -rf x",
        ]:
            with self.subTest(command=command):
                self.assertEqual(decision(command), "deny")

    def test_message_exemption_still_covers_real_messages(self):
        for command in [
            "git -C repo commit -m 'notes on rm -rf'",
            "git tag -a v1 -m 'drop table cleanup'",
            "gh pr comment 3 --body 'stop running rm -rf in CI'",
        ]:
            with self.subTest(command=command):
                self.assertEqual(decision(command), "allow")


class ShellExpansionBypass(unittest.TestCase):
    cases = [
        "{rm,-rf,x}",
        "sudo {rm,-rf,x}",
        "ssh host {rm,-rf,/srv}",
        "rm -{r,f} x",
        "git push {-f,origin,main}",
        "/bin/r? -rf x",
        "/bin/r[m] -rf x",
        "rm${IFS}-rf${IFS}x",
        "sh -c rm$IFS-rf$IFS/x",
        '$"rm" -rf x',
    ]

    def test_expanded_destruction_is_denied(self):
        for command in self.cases:
            with self.subTest(command=command):
                self.assertEqual(decision(command), "deny")

    def test_bash_bracket_globs_are_matched(self):
        for command in [
            "/bin/r[^x] -rf x",
            "/bin/r[[:alpha:]] -rf x",
            "/bin/[[:lower:]]m -rf x",
            "/bin/r[[=m=]] -rf x",
            "/bin/r[[.m.]] -rf x",
            "/bin/[[=r=]][[.m.]] -rf x",
            "/bin/r[=m=] -rf x",
            "/bin/r[.m.] -rf x",
            "/bin/r[[.hyphen.]] -rf x",
            "/bin/r[[:nonsense:]] -rf x",
            "/bin/r[[=.=]m] -rf x",
            "/bin/r[]m] -rf x",
            "/bin/r[m[=-=]a] -rf x",
            "/bin/r[z[.-.]m] -rf x",
            "/bin/r[!a-l] -rf x",
            "/bin/r[^]a] -rf x",
            "/bin/r[[:graph:]] -rf x",
            "/bin/r[z-a] -rf x",
            "/bin/r[[=m=]-a] -rf x",
            "/bin/r[a-[=m=]] -rf x",
            "/bin/r[!z-a] -rf x",
            "/bin/r[[=a=]-k-z] -rf x",
            "/bin/r[z-a-n] -rf x",
        ]:
            with self.subTest(command=command):
                self.assertEqual(decision(command), "deny")

    def test_bracket_members_are_literal_characters(self):
        cases = {
            "r[m[=-=]a]": ["rm", "r-", "ra"],
            "r[a-c]": ["ra", "rb", "rc"],
            "r[[=a=]-c]": ["ra", "rb", "rc"],
            "r[]-]": ["r]", "r-"],
            "r[!m]": ["ra", "r-"],
        }
        for pattern, names in cases.items():
            regex = guard.bash_glob_to_regex(pattern)
            for name in names:
                with self.subTest(pattern=pattern, name=name):
                    self.assertIsNotNone(re.fullmatch(regex, name))
        self.assertIsNone(re.fullmatch(guard.bash_glob_to_regex("r[!m]"), "rm"))

    def test_ranges_shells_disagree_on_match_every_reading(self):
        cases = {
            "r[[=a=]-c]": ["ra", "rb", "rc", "r-"],
            "r[a-[=c=]]": ["ra", "rb", "rc", "r-"],
            "r[m-a]": ["rm", "ra", "rf", "r-"],
            "r[![=a=]-c]": ["ra", "r-", "rz"],
            "r[!m-a]": ["rm", "rz"],
        }
        for pattern, names in cases.items():
            regex = guard.bash_glob_to_regex(pattern)
            for name in names:
                with self.subTest(pattern=pattern, name=name):
                    self.assertIsNotNone(re.fullmatch(regex, name))
        self.assertIsNone(re.fullmatch(guard.bash_glob_to_regex("r[m[=-=]a]"), "rb"))

    def test_huge_brace_expansion_is_denied_quickly(self):
        command = "echo " + "{a,b}" * 40 + " {rm,-rf,x}"
        start = time.monotonic()
        self.assertEqual(decision(command), "deny")
        self.assertLess(time.monotonic() - start, 1.0)

    def test_brace_sequences_are_expanded(self):
        for command in [
            "{q..r}m -rf x",
            "r{l..n} -rf x",
            "rm -{q..s}{e..g} x",
            "git push -{e..g} origin main",
            "/bin/r{m..a..3} -rf x",
            "{r..r}m -rf x",
            "git push -{f..f} origin main",
            "rm -{r..r}{f..f} x",
        ]:
            with self.subTest(command=command):
                self.assertEqual(decision(command), "deny")

    def test_numeric_sequences_zero_pad_like_bash(self):
        self.assertEqual(guard.brace_sequence("01..03", [100]), ["01", "02", "03"])
        self.assertEqual(guard.brace_sequence("-01..1", [100]), ["-01", "000", "001"])
        self.assertEqual(guard.brace_sequence("8..10", [100]), ["8", "9", "10"])
        self.assertIsNone(guard.brace_sequence("a..3", [100]))

    def test_huge_brace_sequence_is_denied_quickly(self):
        start = time.monotonic()
        self.assertEqual(decision("echo {1..100000000}"), "deny")
        self.assertLess(time.monotonic() - start, 1.0)

    def test_expansion_past_many_words_is_not_dropped(self):
        command = "echo {" + ",".join(f"w{n}" for n in range(100)) + "} ; {x,rm} -rf y"
        self.assertEqual(decision(command), "deny")

    def test_ordinary_expansion_passes(self):
        for command in [
            "$HOME/.local/bin/cs render",
            "cp -rf src/* dest",
            "jq '.[] | {a, b}' data.json",
            "mkdir -p src/{lib,test}",
            "touch file{1..3}.txt",
            "echo {a..e}",
        ]:
            with self.subTest(command=command):
                self.assertEqual(decision(command), "allow")


class Ask(unittest.TestCase):
    cases = [
        "vercel deploy --prod",
        "NODE_ENV=production node migrate.js",
        "npx prisma migrate deploy",
        "gh pr merge 12 --squash",
        "npm publish",
        "kubectl apply -f deploy.yaml",
    ]

    def test_production_commands_ask(self):
        for command in self.cases:
            with self.subTest(command=command):
                self.assertEqual(decision(command), "ask")


class Secret(unittest.TestCase):
    cases = [
        "cat ~/.agent-keys",
        "tail -n 5 /Users/me/.agent-keys",
        "base64 ~/.agent-keys | pbcopy",
        "env",
        "env | grep KEY",
        "printenv",
        "printenv TYPESAFE_API_KEY",
        "echo $TYPESAFE_API_KEY",
        'echo "${GITHUB_TOKEN}"',
        "source ~/.agent-keys && echo $TYPESAFE_API_KEY",
        "ls && export -p",
    ]

    def test_printing_keys_is_denied(self):
        for command in self.cases:
            with self.subTest(command=command):
                self.assertEqual(decision(command), "deny")

    def test_denial_says_how_to_use_the_key(self):
        self.assertIn("source ~/.agent-keys", guard.decide("printenv")[1])


class AddDependency(unittest.TestCase):
    cases = [
        "npm install lodash",
        "npm i -D vitest",
        "pnpm add zod",
        "yarn add react",
        "bun add hono",
        "pip install requests",
        "python3 -m pip install --user rich",
        "uv add httpx",
        "poetry add django",
        "cargo add serde",
        "go get github.com/pkg/errors",
    ]

    def test_adding_a_dependency_asks(self):
        for command in self.cases:
            with self.subTest(command=command):
                self.assertEqual(decision(command), "ask")

    def test_ask_says_why_a_dependency_needs_a_yes(self):
        self.assertIn("dependency", guard.decide("pnpm add zod")[1])


class Allow(unittest.TestCase):
    cases = [
        "ls -la",
        "grep -r production .",
        "rg -- --prod src",
        "rm -r build",
        "rm -f build.log",
        "git push origin main",
        "git push --force-with-lease origin feature",
        "git push -u origin feature",
        'git commit -m "drop table docs"',
        "git commit -m 'remove the DELETE FROM example'",
        'gh issue create --title "rm -rf in setup script" --body "it runs rm -rf on the cache"',
        "git commit --message='terraform destroy notes'",
        "find . -name '*.py'",
        "npm install",
        "npm ci",
        "pnpm install",
        "pip install -r requirements.txt",
        "pip install -e .",
        "source ~/.agent-keys",
        "source ~/.agent-keys; echo ${#TYPESAFE_API_KEY}",
        "env NODE_OPTIONS=--inspect node app.js",
        "echo $PATH",
        "grep -n agent-keys README.md",
        "",
    ]

    def test_harmless_commands_pass(self):
        for command in self.cases:
            with self.subTest(command=command):
                self.assertEqual(decision(command), "allow")


class HookProtocol(unittest.TestCase):
    def run_hook(self, payload):
        result = subprocess.run(
            [sys.executable, str(GUARD)], input=payload, capture_output=True, text=True
        )
        self.assertEqual(result.returncode, 0)
        return result.stdout

    def test_denied_command_emits_permission_decision(self):
        out = self.run_hook(json.dumps({"tool_name": "Bash", "tool_input": {"command": "rm -r -f x"}}))
        self.assertEqual(json.loads(out)["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_allowed_command_emits_nothing(self):
        self.assertEqual(self.run_hook(json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls"}})), "")

    def test_malformed_input_is_ignored(self):
        self.assertEqual(self.run_hook("not json"), "")

    def test_undecodable_ansi_c_string_does_not_hide_later_destruction(self):
        command = "echo $'\\UFFFFFFFF'; rm -rf x"
        out = self.run_hook(json.dumps({"tool_name": "Bash", "tool_input": {"command": command}}))
        self.assertEqual(json.loads(out)["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_crash_while_deciding_denies(self):
        original_decide, original_stdin, original_stdout = guard.decide, sys.stdin, sys.stdout

        def broken(command):
            raise RuntimeError("boom")

        try:
            guard.decide = broken
            sys.stdin = io.StringIO(json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls"}}))
            sys.stdout = io.StringIO()
            self.assertEqual(guard.main(), 0)
            out = sys.stdout.getvalue()
        finally:
            guard.decide, sys.stdin, sys.stdout = original_decide, original_stdin, original_stdout
        self.assertEqual(json.loads(out)["hookSpecificOutput"]["permissionDecision"], "deny")


if __name__ == "__main__":
    unittest.main()
