#!/bin/zsh
# Points this machine's agent config locations at this repo. Safe to re-run.
set -e
repo=${0:a:h}
stamp=$(date +%Y%m%d%H%M%S)

link() {
  if [ -e "$2" ] && [ ! -L "$2" ]; then
    mv "$2" "$2.bak.$stamp"
    echo "Backed up $2"
  fi
  ln -sfn "$1" "$2"
}

mkdir -p ~/.claude/skills ~/.codex
link "$repo/AGENTS.md" ~/.claude/AGENTS.md
link AGENTS.md ~/.claude/CLAUDE.md
link ~/.claude/AGENTS.md ~/.codex/AGENTS.md
for skill in "$repo"/skills/*(N/); do
  link "$skill" ~/.claude/skills/${skill:t}
done
