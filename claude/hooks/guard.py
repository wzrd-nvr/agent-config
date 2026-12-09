#!/usr/bin/env python3
"""PreToolUse guard for Bash commands.

Tiers:
  deny   — irreversible destruction of data or infrastructure. Never runs.
  secret — prints an API key or the key file. Never runs.
  ask    — touches production, or adds a dependency. Falls back to a human
           prompt even in auto mode.

The point of putting this in a hook rather than in CLAUDE.md: a rule written in
a prompt is a request, a rule enforced in the call path is a rule. A freeze
that only exists in the conversation is not a freeze.

This is a best-effort tripwire for agent mistakes and steered agents, not a
sandbox: eval, variables used as command names, base64-decoded payloads,
scripts written to disk and run later, and similar indirection are out of its
reach.
"""
import json
import re
import shlex
import string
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

# Key values live in ~/.agent-keys and the environment. Sourcing the file and
# measuring a key (${#NAME}) stay allowed; printing either does not.
SECRET_NAME = r"\w*(KEY|TOKEN|SECRET|PASSWORD)\w*"
SECRET = [
    (r"\b(cat|bat|less|more|head|tail|nl|strings|xxd|od|hexdump|base64|cp|scp)\b[^;|&]*\.agent-keys\b", "reading the key file"),
    (r"(^|[;|&(]\s*)(env|printenv|export\s+-p)\s*($|[;|&)])", "printing the whole environment"),
    (rf"\bprintenv\s+{SECRET_NAME}", "printing an API key"),
    (rf"\b(echo|printf)\b[^;|&]*\$\{{?(?!#){SECRET_NAME}", "printing an API key"),
]

PACKAGE_ASK = [
    (r"\bnpm\s+(install|i|add)\b(\s+-\S+)*\s+[^-\s]", "npm package install"),
    (r"\b(pnpm|yarn|bun)\s+add\b", "package add"),
    (r"\bpip3?\s+install\b(?!.*\s-[rce]\b)(\s+-\S+)*\s+[^-\s]", "pip package install"),
    (r"\b(uv|poetry|cargo)\s+add\b|\buv\s+pip\s+install\b|\bgo\s+get\b|\bgem\s+install\b", "package add"),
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

# Commit, PR and issue bodies are prose, not commands: a message containing
# the words "delete from" is not a deletion. Only git and gh get this
# exemption, and command substitutions inside a body are still checked,
# because the shell runs those.
GIT_MESSAGE_SUBCOMMANDS = {"commit", "tag", "merge", "notes", "stash"}
GH_MESSAGE_GROUPS = {"pr", "issue", "release"}
GIT_OPTIONS_WITH_VALUE = {"-C", "-c"}
MESSAGE_FLAGS = ("-m", "--message", "--body", "--title")
LONG_MESSAGE_PREFIXES = tuple(f"{flag}=" for flag in MESSAGE_FLAGS if flag.startswith("--"))

SUBSTITUTION = "$("
MAX_NESTING = 6
ANSI_C_QUOTE = re.compile(r"\$'((?:[^'\\]|\\.)*)'")
IFS_EXPANSION = re.compile(r"\$\{IFS\}|\$IFS\b")
MAX_BRACE_EXPANSION_STEPS = 512
BRACE_SEQUENCE = re.compile(r"^(-?\d+|[A-Za-z])\.\.(-?\d+|[A-Za-z])(?:\.\.(-?\d+))?$")
MAX_BRACKET_RANGE = 2048
POSIX_CLASSES = {
    "alpha": string.ascii_letters,
    "alnum": string.ascii_letters + string.digits,
    "lower": string.ascii_lowercase,
    "upper": string.ascii_uppercase,
    "digit": string.digits,
    "xdigit": string.hexdigits,
    "word": string.ascii_letters + string.digits + "_",
    "punct": string.punctuation,
    "space": " \t\n\r\x0b\x0c",
    "blank": " \t",
    "cntrl": "".join(chr(c) for c in range(32)) + "\x7f",
}
ANSI_C_SIMPLE = {
    "a": "\a", "b": "\b", "e": "\x1b", "E": "\x1b", "f": "\f", "n": "\n", "r": "\r",
    "t": "\t", "v": "\v", "\\": "\\", "'": "'", '"': '"', "?": "?",
}
ANSI_C_DIGITS = {"x": (16, 2), "u": (16, 4), "U": (16, 8)}
OCTAL = "01234567"
HEX = "0123456789abcdefABCDEF"


def take_digits(body, start, alphabet, limit):
    end = start
    while end < len(body) and end - start < limit and body[end] in alphabet:
        end += 1
    return body[start:end], end


def decode_ansi_c(match):
    """Decode a $'...' string the way bash does, keeping escapes it cannot represent as text."""
    body, out, i = match.group(1), [], 0
    while i < len(body):
        if body[i] != "\\" or i + 1 == len(body):
            out.append(body[i])
            i += 1
            continue
        escape, i = body[i + 1], i + 2
        if escape in ANSI_C_SIMPLE:
            out.append(ANSI_C_SIMPLE[escape])
        elif escape in OCTAL:
            digits, i = take_digits(body, i, OCTAL, 2)
            out.append(chr(int(escape + digits, 8) & 0xFF))
        elif escape in ANSI_C_DIGITS:
            base, limit = ANSI_C_DIGITS[escape]
            digits, i = take_digits(body, i, HEX, limit)
            code = int(digits, base) if digits else None
            out.append(chr(code) if code is not None and code <= sys.maxunicode else "\\" + escape + digits)
        elif escape == "c" and i < len(body):
            out.append(chr(ord(body[i]) & 0x1F))
            i += 1
        else:
            out.append("\\" + escape)
    return shlex.quote("".join(out))


def tokenize(text):
    text = ANSI_C_QUOTE.sub(decode_ansi_c, text)
    text = IFS_EXPANSION.sub(" ", text)
    text = text.replace("\\\n", "").replace("\n", " ; ")
    # Backticks become "$(" so they open a substitution both outside quotes
    # (where "$" and "(" split into separators) and inside double quotes
    # (where the token keeps "$(" and is checked recursively).
    text = text.replace("`", f" {SUBSTITUTION} ")
    lexer = shlex.shlex(text, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        return list(lexer)
    except ValueError:
        return text.split()


def is_separator(token):
    return token == "$" or all(c in "();<>|&" for c in token)


def split_segments(tokens):
    """Commands between shell operators; each operator kept as its own one-token list."""
    parts, current = [], []
    for token in tokens:
        if is_separator(token):
            if current:
                parts.append(current)
            parts.append([token])
            current = []
        else:
            current.append(token)
    if current:
        parts.append(current)
    return parts


def command_name(token):
    return token.rsplit("/", 1)[-1]


def head(segment):
    words = list(segment)
    while words and "=" in words[0] and not words[0].startswith("-"):
        words = words[1:]
    return command_name(words[0]) if words else ""


def message_flags_start(segment):
    """Index after `git <message subcommand>` or `gh <pr|issue|release>`, or None."""
    i = 0
    while i < len(segment) and "=" in segment[i] and not segment[i].startswith("-"):
        i += 1
    if i >= len(segment):
        return None
    name, i = command_name(segment[i]), i + 1
    while i < len(segment) and segment[i].startswith("-"):
        i += 2 if segment[i] in GIT_OPTIONS_WITH_VALUE else 1
    if i >= len(segment):
        return None
    if (name == "git" and segment[i] in GIT_MESSAGE_SUBCOMMANDS) or (
        name == "gh" and segment[i] in GH_MESSAGE_GROUPS
    ):
        return i + 1
    return None


def split_message_bodies(segment):
    """The segment without git/gh message bodies, and the bodies that were removed."""
    start = message_flags_start(segment)
    if start is None:
        return segment, []
    kept, bodies, skip_next = list(segment[:start]), [], False
    for token in segment[start:]:
        if skip_next:
            bodies.append(token)
            skip_next = False
        elif token in MESSAGE_FLAGS:
            kept.append(token)
            skip_next = True
        elif token.startswith(LONG_MESSAGE_PREFIXES):
            bodies.append(token.split("=", 1)[1])
        else:
            kept.append(token)
    return kept, bodies


def short_flags(token):
    return token[1:] if token.startswith("-") and not token.startswith("--") else ""


def abbreviates(token, option, minimum):
    return token.startswith("--") and len(token) >= minimum and option.startswith(token)


def split_top_level_commas(text):
    parts, depth, start = [], 0, 0
    for i, c in enumerate(text):
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        elif c == "," and depth == 0:
            parts.append(text[start:i])
            start = i + 1
    parts.append(text[start:])
    return parts


class ExpansionTooLarge(Exception):
    pass


def brace_expand(word, budget):
    """Bash comma brace expansion; quoting is already gone, so quoted braces expand too.

    `budget` is a one-item list shared across the whole segment, so the total
    work is bounded no matter how the braces nest or repeat.
    """
    budget[0] -= 1
    if budget[0] < 0:
        raise ExpansionTooLarge
    depth, start = 0, None
    for i, c in enumerate(word):
        if c == "{":
            if depth == 0:
                start = i
            depth += 1
        elif c == "}" and depth:
            depth -= 1
            if depth == 0:
                body = word[start + 1:i]
                alternatives = split_top_level_commas(body)
                sequence = brace_sequence(body, budget) if len(alternatives) == 1 else None
                if sequence is not None:
                    alternatives = sequence
                if len(alternatives) > 1 or sequence is not None:
                    words = []
                    for alternative in alternatives:
                        words.extend(brace_expand(word[:start] + alternative + word[i + 1:], budget))
                    return words
    return [word]


def brace_sequence(body, budget):
    """Expand a bash {a..b} or {a..b..step} sequence, or return None if `body` is not one."""
    match = BRACE_SEQUENCE.match(body)
    if not match:
        return None
    first, last, step = match.groups()
    numeric = first.lstrip("-").isdigit() and last.lstrip("-").isdigit()
    if not numeric and not (first.isalpha() and last.isalpha()):
        return None
    low, high = (int(first), int(last)) if numeric else (ord(first), ord(last))
    step = abs(int(step)) if step and int(step) else 1
    count = abs(high - low) // step + 1
    budget[0] -= count
    if budget[0] < 0:
        raise ExpansionTooLarge
    direction = 1 if high >= low else -1
    values = range(low, high + direction, step * direction)
    if not numeric:
        return [chr(v) for v in values]
    padded = any(len(e.lstrip("-")) > 1 and e.lstrip("-").startswith("0") for e in (first, last))
    width = max(len(first), len(last)) if padded else 0
    return [f"{v:0{width}d}" for v in values]


def parse_bracket(pattern, start):
    """Translate the bash bracket expression at `start` into a regex character class.

    Returns (regex, index after the expression), or None when `[` is a
    literal. Members are collected as explicit characters and escaped one by
    one, so no member can change the meaning of another. Anything it cannot
    translate exactly becomes `.`, which matches any character, so the guard
    errs toward recognizing a command.
    """
    i = start + 1
    negated = i < len(pattern) and pattern[i] in "!^"
    i += negated
    # ("plain", c) and ("collating", c) from [.c.] are ordinary range
    # endpoints; ("equivalence", c) from [=c=] is a single character whose
    # behavior as a range endpoint varies between shells; ("set", chars);
    # ("any", None).
    members = []
    first = True
    while i < len(pattern) and (pattern[i] != "]" or first):
        first = False
        if pattern[i] == "[" and i + 1 < len(pattern) and pattern[i + 1] in ":=.":
            delimiter = pattern[i + 1]
            close = pattern.find(delimiter + "]", i + 2)
            if close == -1:
                return None
            name = pattern[i + 2:close]
            if delimiter == ":":
                chars = POSIX_CLASSES.get(name)
                members.append(("set", chars) if chars else ("any", None))
            elif len(name) == 1:
                members.append(("collating" if delimiter == "." else "equivalence", name))
            else:
                members.append(("any", None))
            i = close + 2
        else:
            members.append(("plain", pattern[i]))
            i += 1
    if i >= len(pattern):
        return None

    # Where shells disagree (an equivalence class as a range endpoint, a
    # reversed range), the readings can regroup the rest of the bracket too,
    # e.g. [[=a=]-k-z] read as a, -, k-z, so the whole bracket matches anything.
    endpoint_kinds = ("plain", "collating", "equivalence")
    chars, matches_anything, ambiguous, k = set(), False, False, 0
    while k < len(members):
        kind, value = members[k]
        is_range = (
            kind in endpoint_kinds
            and k + 2 < len(members)
            and members[k + 1] == ("plain", "-")
            and members[k + 2][0] in endpoint_kinds
        )
        if is_range:
            end_kind, end = members[k + 2]
            low, high = ord(value), ord(end)
            if "equivalence" in (kind, end_kind) or high < low:
                ambiguous = True
            if abs(high - low) > MAX_BRACKET_RANGE:
                matches_anything = True
            else:
                chars.update(chr(c) for c in range(min(low, high), max(low, high) + 1))
            k += 3
            continue
        if kind == "any":
            matches_anything = True
        elif kind == "set":
            chars.update(value)
        else:
            chars.add(value)
        k += 1

    if matches_anything or ambiguous or (negated and not chars):
        return ".", i + 1
    if not chars:
        return "(?!)", i + 1
    body = "".join(re.escape(c) for c in sorted(chars))
    return "[" + ("^" if negated else "") + body + "]", i + 1


def bash_glob_to_regex(pattern):
    out, i = [], 0
    while i < len(pattern):
        c = pattern[i]
        if c == "[":
            parsed = parse_bracket(pattern, i)
            if parsed:
                text, i = parsed
                out.append(text)
                continue
            out.append(re.escape(c))
        elif c == "*":
            out.append(".*")
        elif c == "?":
            out.append(".")
        else:
            out.append(re.escape(c))
        i += 1
    return "".join(out)


def names_command(word, command):
    """Whether this word could run `command`, after globbing and $"..." quoting."""
    name = command_name(word).lstrip("$")
    if name == command:
        return True
    return (
        name != "*"
        and any(c in name for c in "*?[")
        and re.fullmatch(bash_glob_to_regex(name), command, re.DOTALL) is not None
    )


def find_command(words, command):
    return next((i for i, word in enumerate(words) if names_command(word, command)), None)


def segment_denial(segment):
    budget = [MAX_BRACE_EXPANSION_STEPS]
    try:
        segment = [word for token in segment for word in brace_expand(token, budget)]
    except ExpansionTooLarge:
        return "brace expansion too large to check"

    rm = find_command(segment, "rm")
    if rm is not None:
        args = segment[rm + 1:]
        recursive = any(abbreviates(t, "--recursive", 3) or set("rR") & set(short_flags(t)) for t in args)
        force = any(abbreviates(t, "--force", 3) or "f" in short_flags(t) for t in args)
        if recursive and force:
            return "recursive force delete"

    if find_command(segment, "find") is not None and "-delete" in segment:
        return "find -delete"

    if find_command(segment, "git") is not None and "push" in segment:
        args = segment[segment.index("push") + 1:]
        if any(
            abbreviates(t, "--force", 3)
            or abbreviates(t, "--mirror", 4)
            or "f" in short_flags(t)
            or (t.startswith("+") and len(t) > 1)
            for t in args
        ):
            return "git force push"

    return None


def is_inspection(segment):
    return head(segment) in READ_ONLY and not UNSAFE_FLAGS & set(segment)


def needs_nested_check(token):
    return not is_separator(token) and (SUBSTITUTION in token or any(c.isspace() for c in token))


def check(command, depth=0, ask_allowed=True):
    """Return (deny_label, ask_label) for this command and every command nested in its arguments."""
    if depth > MAX_NESTING:
        return "command nested too deeply to check", None

    parts = split_segments(tokenize(command))
    nested = []
    kept_parts = []
    ask = None
    for part in parts:
        if is_separator(part[0]):
            kept_parts.append(part)
            continue
        segment, bodies = split_message_bodies(part)
        kept_parts.append(segment)

        label = segment_denial(segment)
        if label:
            return label, None

        inspection = is_inspection(segment)
        if ask_allowed and not inspection and ask is None:
            segment_text = " ".join(segment)
            ask = next((label for pattern, label in ASK + PACKAGE_ASK if re.search(pattern, segment_text, re.IGNORECASE)), None)

        # An argument with spaces may be a command run by sh -c, ssh, xargs and
        # the like. Inside a read-only segment it is usually just a search
        # pattern, so only a substitution there can reach the ASK tier.
        for token in segment:
            if needs_nested_check(token):
                nested.append((token, ask_allowed and (not inspection or SUBSTITUTION in token)))
        nested.extend((body, ask_allowed) for body in bodies if SUBSTITUTION in body)

    text = " ".join(token for part in kept_parts for token in part)
    label = next((label for pattern, label in DENY + SECRET if re.search(pattern, text, re.IGNORECASE)), None)
    if label:
        return label, None

    for token, nested_ask_allowed in nested:
        nested_deny, nested_ask = check(token, depth + 1, nested_ask_allowed)
        if nested_deny:
            return nested_deny, None
        ask = ask or nested_ask
    return None, ask


def decide(cmd: str):
    if not cmd.strip():
        return None
    deny, ask = check(cmd)
    if deny in {label for _, label in SECRET}:
        return "deny", (
            f"guard: blocked {deny}. Key values never go into a transcript. "
            f"Run `source ~/.agent-keys` and use the variable, or check it with `echo ${{#NAME}}`."
        )
    if deny:
        return "deny", (
            f"guard: blocked {deny}. This is irreversible, so it does not run from an agent "
            f"call path. Propose it as a PR, a migration plan, or a command for the user to run."
        )
    if ask in {label for _, label in PACKAGE_ASK}:
        return "ask", (
            f"guard: {ask}. A new dependency needs a human yes. Say why the repo's code, "
            f"the stdlib, or an installed dependency can't do this."
        )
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
    try:
        verdict = decide(command)
    except Exception as error:
        verdict = "deny", (
            f"guard: could not check this command ({type(error).__name__}), so it does not run. "
            f"Simplify it, or hand it to the user to run."
        )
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
