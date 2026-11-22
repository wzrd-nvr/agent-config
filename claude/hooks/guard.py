#!/usr/bin/env python3
"""PreToolUse guard for Bash commands.

Two tiers:
  deny — irreversible destruction of data or infrastructure. Never runs.
  ask  — touches production. Falls back to a human prompt even in auto mode.

The point of putting this in a hook rather than in CLAUDE.md: a rule written in
a prompt is a request, a rule enforced in the call path is a rule. A freeze
that only exists in the conversation is not a freeze.

This is a best-effort tripwire for agent mistakes and steered agents, not a
sandbox: eval, base64-decoded payloads, scripts written to disk and run later,
and similar indirection are out of its reach.
"""
import json
import re
import shlex
import sys

DENY = [
    (r"\bdrop\s+(table|database|schema|index|column)\b", "SQL DROP"),
    (r"\btruncate\s+(table\s+)?[\w\"`.]+", "SQL TRUNCATE"),
    (r"\bdelete\s+from\b", "SQL DELETE FROM"),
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

# A segment headed by one of these is treated as inspection and skips the ASK
# tier, so that grepping for the word "production" is not mistaken for
# deploying to it. DENY checks always run.
READ_ONLY = {
    "grep", "rg", "ag", "cat", "bat", "head", "tail", "less", "more", "wc",
    "sort", "uniq", "cut", "tr", "nl", "column", "jq", "yq", "echo", "printf",
    "ls", "tree", "file", "stat", "diff", "which", "type", "basename", "dirname",
}
UNSAFE_FLAGS = {"-i", "--in-place", "-delete", "-exec"}

# Commit and issue bodies are prose, not commands: a message containing the
# words "delete from" is not a deletion. Command substitutions inside them are
# still extracted and checked, because the shell runs those.
MESSAGE_FLAGS = ("-m", "--message", "--body", "--title")
SUBSTITUTION = "$("
MAX_NESTING = 5


def tokenize(text):
    # Backticks become "$(" so they open a substitution both outside quotes
    # (where "$" and "(" split into separators) and inside double quotes
    # (where the token keeps "$(" and is checked recursively).
    text = text.replace("\n", " ; ").replace("`", f" {SUBSTITUTION} ")
    lexer = shlex.shlex(text, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        return list(lexer)
    except ValueError:
        return text.split()


def is_separator(token):
    return token == "$" or all(c in "();<>|&" for c in token)


def token_lists(command, depth=0):
    """The command's tokens, then the tokens of every quoted substitution in it."""
    tokens = tokenize(command)
    lists = [tokens]
    if depth < MAX_NESTING:
        for token in tokens:
            if SUBSTITUTION in token and not is_separator(token):
                lists.extend(token_lists(token, depth + 1))
    return lists


def drop_message_bodies(tokens):
    kept, skip_next = [], False
    for token in tokens:
        if skip_next:
            skip_next = False
            continue
        if token in MESSAGE_FLAGS:
            skip_next = True
        elif token.startswith(tuple(f"{flag}=" for flag in MESSAGE_FLAGS if flag.startswith("--"))):
            continue
        kept.append(token)
    return kept


def split_segments(tokens):
    segments, current = [], []
    for token in tokens:
        if is_separator(token):
            if current:
                segments.append(current)
            current = []
        else:
            current.append(token)
    if current:
        segments.append(current)
    return segments


def command_name(token):
    return token.rsplit("/", 1)[-1]


def head(segment):
    words = list(segment)
    while words and "=" in words[0] and not words[0].startswith("-"):
        words = words[1:]
    return command_name(words[0]) if words else ""


def short_flags(token):
    return token[1:] if token.startswith("-") and not token.startswith("--") else ""


def segment_denial(segment):
    names = [command_name(t) for t in segment]

    if "rm" in names:
        args = segment[names.index("rm") + 1:]
        recursive = any(t == "--recursive" or set("rR") & set(short_flags(t)) for t in args)
        force = any(t == "--force" or "f" in short_flags(t) for t in args)
        if recursive and force:
            return "recursive force delete"

    if "find" in names and "-delete" in segment:
        return "find -delete"

    if "git" in names and "push" in segment:
        args = segment[segment.index("push") + 1:]
        if any(
            t in ("--force", "--mirror")
            or "f" in short_flags(t)
            or (t.startswith("+") and len(t) > 1)
            for t in args
        ):
            return "git force push"

    return None


def is_inspection(segment):
    return head(segment) in READ_ONLY and not UNSAFE_FLAGS & set(segment)


def decide(cmd: str):
    if not cmd.strip():
        return None
    ask = None
    for tokens in token_lists(cmd):
        tokens = drop_message_bodies(tokens)
        segments = split_segments(tokens)
        text = " ".join(tokens)

        label = next((label for s in segments if (label := segment_denial(s))), None)
        if label is None:
            label = next((label for pattern, label in DENY if re.search(pattern, text, re.IGNORECASE)), None)
        if label is not None:
            return "deny", (
                f"guard: blocked {label}. This is irreversible, so it does not run from an agent "
                f"call path. Propose it as a PR, a migration plan, or a command for the user to run."
            )

        if ask is None:
            for segment in segments:
                if is_inspection(segment):
                    continue
                segment_text = " ".join(segment)
                ask = next((label for pattern, label in ASK if re.search(pattern, segment_text, re.IGNORECASE)), None)
                if ask:
                    break

    if ask:
        return "ask", f"guard: {ask}. Production-touching, so it needs an explicit human yes."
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
