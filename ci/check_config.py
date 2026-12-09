#!/usr/bin/env python3
"""Static checks for this repo's config: JSON parses, skills register, settings hooks point at real files."""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
HOOK_PATH = re.compile(r"~/agent-config/(\S+)")


def json_errors():
    for path in ROOT.rglob("*.json"):
        if "node_modules" in path.parts:
            continue
        try:
            json.loads(path.read_text())
        except json.JSONDecodeError as error:
            yield f"{path.relative_to(ROOT)}: invalid JSON ({error})"


def skill_errors():
    for skill in sorted((ROOT / "skills").iterdir()):
        if not skill.is_dir():
            continue
        manifest = skill / "SKILL.md"
        match = FRONTMATTER.match(manifest.read_text()) if manifest.is_file() else None
        if not match:
            yield f"skills/{skill.name}: SKILL.md missing or has no frontmatter"
            continue
        fields = dict(line.split(":", 1) for line in match.group(1).splitlines() if re.match(r"^\w[\w-]*:", line))
        if fields.get("name", "").strip() != skill.name:
            yield f"skills/{skill.name}: frontmatter name is {fields.get('name', '').strip()!r}, not the folder name"
        if not fields.get("description", "").strip():
            yield f"skills/{skill.name}: frontmatter has no description"


def hook_errors():
    settings = json.loads((ROOT / "claude/settings.base.json").read_text())
    for groups in settings.get("hooks", {}).values():
        for group in groups:
            for hook in group["hooks"]:
                for relative in HOOK_PATH.findall(hook.get("command", "")):
                    if not (ROOT / relative).is_file():
                        yield f"settings.base.json: hook runs missing file {relative}"


def third_party_errors():
    for number, line in enumerate((ROOT / "third-party-skills.txt").read_text().splitlines(), 1):
        if line.strip() and not line.startswith("#") and len(line.split()) != 2:
            yield f"third-party-skills.txt:{number}: expected NAME SOURCE"


def main():
    errors = [*json_errors(), *skill_errors(), *hook_errors(), *third_party_errors()]
    for error in errors:
        print(error)
    print(f"{len(errors)} config problem(s)" if errors else "config OK")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
