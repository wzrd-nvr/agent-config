#!/usr/bin/env python3
"""PreToolUse guard for Bash commands.

Two tiers:
  deny — irreversible destruction of data or infrastructure. Never runs.
  ask  — touches production. Falls back to a human prompt even in auto mode.

The point of putting this in a hook rather than in CLAUDE.md: a rule written in
a prompt is a request, a rule enforced in the call path is a rule. A freeze
that only exists in the conversation is not a freeze.
"""
import json
import re
import sys

DENY = [
    (r"\bdrop\s+(table|database|schema|index|column)\b", "SQL DROP"),
    (r"\btruncate\s+(table\s+)?[\w\"`.]+", "SQL TRUNCATE"),
    (r"\bdelete\s+from\b", "SQL DELETE FROM"),
    (r"\brm\s+-[a-zA-Z]*[rR][a-zA-Z]*f|\brm\s+-[a-zA-Z]*f[a-zA-Z]*[rR]", "recursive force delete"),
    (r"\bgit\s+push\b[^|;&]*(--force(?!-with-lease)|\s-f\b)", "git force push"),
    (r"\bgit\s+(reset\s+--hard|clean\s+-[a-zA-Z]*f)", "destructive git working-tree reset"),
    (r"\bkubectl\s+(delete|drain)\b", "kubectl delete/drain"),
    (r"\bterraform\s+(destroy|apply)\b", "terraform apply/destroy"),
    (r"\baws\s+s3\s+rm\b|\bterminate-instances\b|\bdelete-(bucket|db-instance|cluster|stack)\b", "AWS destructive call"),
    (r"\bdocker\s+(system\s+prune|volume\s+rm)\b", "docker prune/volume rm"),
    (r"\b(fly|flyctl)\s+.*\bdestroy\b|\bheroku\s+pg:reset\b", "PaaS resource destroy"),
    (r"\bdd\s+.*\bof=/dev/", "raw device write"),
    (r"\bmkfs(\.|\s)", "filesystem format"),
    (r">\s*/dev/(sd|nvme|disk)", "raw device write"),
]

ASK = [
    (r"--prod\b|--production\b", "production flag"),
    (r"\b(ENV|NODE_ENV|RAILS_ENV|APP_ENV|DEPLOY_ENV)=(prod|production)\b", "production environment variable"),
    (r"\bvercel\s+(deploy\s+)?.*--prod|\bvercel\s+promote\b|\bvercel\s+rollback\b", "Vercel production deploy"),
    (r"\b(prisma\s+migrate\s+deploy|alembic\s+upgrade|rails\s+db:migrate|knex\s+migrate:latest)\b", "database migration"),
    (r"\bgh\s+(pr\s+merge|release\s+create|workflow\s+run)\b", "GitHub write that lands on main or ships"),
    (r"\bnpm\s+publish\b|\byarn\s+publish\b|\bpnpm\s+publish\b|\bcargo\s+publish\b|\btwine\s+upload\b", "package publish"),
    (r"\bkubectl\s+(apply|scale|rollout)\b", "cluster mutation"),
]

# A command built only from these is treated as inspection and skipped, so that
# grepping for the word "production" is not mistaken for deploying to it.
READ_ONLY = {
    "grep", "rg", "ag", "cat", "bat", "head", "tail", "less", "more", "wc",
    "sort", "uniq", "cut", "tr", "nl", "column", "jq", "yq", "echo", "printf",
    "ls", "tree", "file", "stat", "diff", "which", "type", "basename", "dirname",
}
UNSAFE_FLAGS = re.compile(r"(^|\s)(-i\b|--in-place\b|-delete\b|-exec\b)")


def is_inspection(cmd: str) -> bool:
    if UNSAFE_FLAGS.search(cmd):
        return False
    segments = re.split(r"\|\||&&|[|;&]", cmd)
    heads = []
    for seg in segments:
        words = seg.strip().split()
        while words and "=" in words[0] and not words[0].startswith("-"):
            words = words[1:]
        if not words:
            continue
        heads.append(words[0].rsplit("/", 1)[-1])
    return bool(heads) and all(h in READ_ONLY for h in heads)


# Commit and issue bodies are prose, not commands: a message containing the
# words "delete from" is not a deletion.
MESSAGE_BODY = re.compile(r"""(-m|--message|--body|--title)(\s+|=)('[^']*'|"[^"]*")""")


def decide(cmd: str):
    if not cmd.strip() or is_inspection(cmd):
        return None
    cmd = MESSAGE_BODY.sub(r"\1 ''", cmd)
    for pattern, label in DENY:
        if re.search(pattern, cmd, re.IGNORECASE):
            return "deny", (
                f"guard: blocked {label}. This is irreversible, so it does not run from an agent "
                f"call path. Propose it as a PR, a migration plan, or a command for the user to run."
            )
    for pattern, label in ASK:
        if re.search(pattern, cmd, re.IGNORECASE):
            return "ask", f"guard: {label}. Production-touching, so it needs an explicit human yes."
    return None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0
    if payload.get("tool_name") not in (None, "Bash"):
        return 0
    command = payload.get("tool_input", {}).get("command", "")
    verdict = decide(command)
    if verdict is None:
        return 0
    decision, reason = verdict
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
            "permissionDecisionReason": reason,
        }
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
