import os
import re
import sys
import errno
import argparse
import secrets
import datetime
from pathlib import Path

CAP = 6
STAGES = ("new", "processed", "archive")
_FAKE = None
FM_ORDER = ["conversation", "from", "to", "type", "in_reply_to", "turn", "thread"]
LOG_HEADER = "## Thread log"


def root_dir():
    return Path(os.environ.get("WALKIETALKIE_ROOT", Path.home() / "walkietalkie"))


def stage_dir(stage):
    return root_dir() / stage


def init_root():
    for s in STAGES:
        (root_dir() / s).mkdir(parents=True, exist_ok=True)


def gen_code():
    global _FAKE
    env = os.environ.get("WALKIETALKIE_FAKE_CODES")
    if env:
        if _FAKE is None:
            _FAKE = env.split(",")
        if _FAKE:
            return _FAKE.pop(0)
        raise RuntimeError("WALKIETALKIE_FAKE_CODES exhausted")
    return secrets.token_hex(2)


def repo_slug(s):
    repo = (s or "").split("/")[0].strip()
    return "".join(c if (c.isalnum() or c in "-_.") else "-" for c in repo)


def parse_frontmatter(text):
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    fm, body = parts[1], parts[2].lstrip("\n")
    meta = {}
    for line in fm.strip().splitlines():
        if ":" not in line:
            continue
        key, _, val = line.partition(":")
        key, val = key.strip(), val.strip()
        if key == "thread":
            meta[key] = [x.strip() for x in val.strip("[]").split(",") if x.strip()]
        elif key == "turn":
            meta[key] = int(val)
        else:
            meta[key] = val
    return meta, body


def serialize(meta, body):
    lines = ["---"]
    for k in FM_ORDER:
        if meta.get(k) is None:
            continue
        v = meta[k]
        if k == "thread":
            v = "[" + ", ".join(v) + "]"
        lines.append(f"{k}: {v}")
    lines.append("---")
    return "\n".join(lines) + "\n\n" + body.rstrip("\n") + "\n"


def conv_folder_name(from_repo, to_repo, date, convcode):
    return f"{from_repo}__{to_repo}__{date}__{convcode}"


def msg_filename(seq, sender_repo, flag, msgcode):
    return f"{seq:02d}__{sender_repo}__{flag}__{msgcode}.md"


def resolve_body(args):
    spec = getattr(args, "body_file", None)
    if spec is not None:
        return sys.stdin.read() if spec == "-" else Path(spec).read_text()
    return args.body


def find_conv_dirs(convcode):
    hits = []
    for stage in STAGES:
        d = stage_dir(stage)
        if d.exists():
            for sub in d.iterdir():
                if sub.is_dir() and sub.name.endswith("__" + convcode):
                    hits.append(sub)
    return hits


def next_seq(convcode):
    n = sum(len(list(d.glob("*.md"))) for d in find_conv_dirs(convcode))
    return n + 1


def extract_log(body):
    if LOG_HEADER not in body:
        return []
    after = body.split(LOG_HEADER, 1)[1]
    return [ln.strip() for ln in after.splitlines() if ln.strip().startswith("- ")]


def build_body(message, log_lines):
    return (message.rstrip("\n") + "\n\n" + LOG_HEADER + "\n"
            + "\n".join(log_lines) + "\n")


def log_entry(seq, sender_repo, flag, fname):
    return f"- {seq:02d} {sender_repo} {flag} {fname}"


def cmd_init(args):
    init_root()
    print(str(root_dir()))
    return 0


def cmd_start(args):
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", args.date):
        print(f"error: --date must be YYYY-MM-DD, got: {args.date!r}", file=sys.stderr)
        return 1
    init_root()
    from_repo = repo_slug(args.from_)
    to_repo = repo_slug(args.to)
    convcode = gen_code()
    msgcode = gen_code()
    conv_name = conv_folder_name(from_repo, to_repo, args.date, convcode)
    d = stage_dir("new") / conv_name
    d.mkdir(parents=True, exist_ok=True)
    fname = msg_filename(1, from_repo, "start", msgcode)
    meta = {"conversation": convcode, "from": args.from_, "to": to_repo,
            "type": "start", "turn": 1, "thread": [convcode]}
    log = [log_entry(1, from_repo, "start", fname)]
    (d / fname).write_text(serialize(meta, build_body(resolve_body(args), log)))
    print(str(d / fname))
    print(f"conversation: {convcode}")
    return 0


def cmd_inbox(args):
    newd = stage_dir("new")
    rows = []
    if newd.exists():
        for conv in sorted(newd.iterdir()):
            if not conv.is_dir():
                continue
            if args.date and args.date not in conv.name:
                continue
            for f in sorted(conv.glob("*.md")):
                meta, _ = parse_frontmatter(f.read_text())
                if repo_slug(meta.get("to", "")) != repo_slug(args.repo):
                    continue
                rows.append((f, meta))
    for f, meta in rows:
        print(f"{f}\tfrom={meta.get('from')}\ttype={meta.get('type')}"
              f"\tturn={meta.get('turn')}\tconv={meta.get('conversation')}")
    if not rows:
        print("(inbox empty)")
    return 0


def cmd_reply(args):
    src = Path(args.to_file)
    if not src.exists():
        print(f"error: --to-file not found: {src}", file=sys.stderr)
        return 1
    meta, body = parse_frontmatter(src.read_text())
    convcode = meta["conversation"]
    new_turn = int(meta["turn"]) + 1
    if new_turn > CAP:
        print(f"HOP CAP reached (turn {new_turn} > {CAP}); stopping. "
              f"Flag a human — do not auto-continue.", file=sys.stderr)
        return 2
    conv_name = src.parent.name
    proc_dir = stage_dir("processed") / conv_name
    proc_dir.mkdir(parents=True, exist_ok=True)
    src.rename(proc_dir / src.name)

    sender = repo_slug(args.from_)
    recipient = repo_slug(meta["from"])
    msgcode = gen_code()
    flag = "close" if args.close else "re"
    mtype = "close" if args.close else "response"
    seq = next_seq(convcode)
    fname = msg_filename(seq, sender, flag, msgcode)
    new_dir = stage_dir("new") / conv_name
    new_dir.mkdir(parents=True, exist_ok=True)

    log = extract_log(body)
    log.append(log_entry(seq, sender, flag, fname))
    new_meta = {"conversation": convcode, "from": args.from_, "to": recipient,
                "type": mtype, "in_reply_to": src.name, "turn": new_turn,
                "thread": meta.get("thread", []) + [msgcode]}
    (new_dir / fname).write_text(serialize(new_meta, build_body(resolve_body(args), log)))
    print(str(new_dir / fname))
    if args.close:
        print("CLOSE flag set")
    return 0


def cmd_archive(args):
    arch_base = stage_dir("archive")
    conv_name = None
    for d in find_conv_dirs(args.conv):
        if d.parent.name == "archive":
            continue
        conv_name = d.name
        target = arch_base / d.name
        target.mkdir(parents=True, exist_ok=True)
        for f in d.glob("*.md"):
            f.rename(target / f.name)
        try:
            d.rmdir()
        except OSError as e:
            if e.errno not in (errno.ENOTEMPTY, errno.ENOENT):
                raise
    if conv_name is None:
        print(f"No active conversation {args.conv}", file=sys.stderr)
        return 1
    print(str(arch_base / conv_name))
    return 0


def cmd_thread(args):
    entries = []
    for d in find_conv_dirs(args.conv):
        for f in d.glob("*.md"):
            meta, _ = parse_frontmatter(f.read_text())
            entries.append((f.name, d.parent.name, meta))
    entries.sort(key=lambda e: e[0])
    for fname, stage, meta in entries:
        print(f"{fname}\tstage={stage}\tfrom={meta.get('from')}"
              f"\ttype={meta.get('type')}\tturn={meta.get('turn')}")
    return 0


def cmd_propose(args):
    log_dir = Path(args.repo_path) / "docs" / "walkietalkie"
    log_dir.mkdir(parents=True, exist_ok=True)
    log = log_dir / "proposals.md"
    ts = os.environ.get("WALKIETALKIE_FAKE_TS") \
        or datetime.datetime.now().isoformat(timespec="seconds")
    header = "" if log.exists() else (
        "# Walkie-talkie proposed actions\n\n"
        "Human approval required before executing any item.\n\n")
    with log.open("a") as f:
        if header:
            f.write(header)
        f.write(f"- [ ] {ts} (conv {args.conv}): {args.action}\n")
    print(str(log))
    return 0


def build_parser():
    p = argparse.ArgumentParser(prog="wt")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init").set_defaults(func=cmd_init)
    sp = sub.add_parser("start")
    sp.add_argument("--from", dest="from_", required=True)
    sp.add_argument("--to", required=True)
    sp.add_argument("--date", required=True)
    body_group = sp.add_mutually_exclusive_group(required=True)
    body_group.add_argument("--body")
    body_group.add_argument("--body-file", dest="body_file")
    sp.set_defaults(func=cmd_start)
    ip = sub.add_parser("inbox")
    ip.add_argument("--repo", required=True)
    ip.add_argument("--date")
    ip.set_defaults(func=cmd_inbox)
    rp = sub.add_parser("reply")
    rp.add_argument("--to-file", dest="to_file", required=True)
    rp.add_argument("--from", dest="from_", required=True)
    body_group_r = rp.add_mutually_exclusive_group(required=True)
    body_group_r.add_argument("--body")
    body_group_r.add_argument("--body-file", dest="body_file")
    rp.add_argument("--close", action="store_true")
    rp.set_defaults(func=cmd_reply)
    ap = sub.add_parser("archive")
    ap.add_argument("--conv", required=True)
    ap.set_defaults(func=cmd_archive)
    tp = sub.add_parser("thread")
    tp.add_argument("--conv", required=True)
    tp.set_defaults(func=cmd_thread)
    pp = sub.add_parser("propose")
    pp.add_argument("--repo-path", dest="repo_path", required=True)
    pp.add_argument("--conv", required=True)
    pp.add_argument("--action", required=True)
    pp.set_defaults(func=cmd_propose)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
