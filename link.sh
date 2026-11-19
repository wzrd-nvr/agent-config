#!/bin/zsh
# Points this machine's agent config locations at this repo. Safe to re-run.
set -e
repo=${0:a:h}
backups=~/.agent-config-backups/$(date +%Y%m%d%H%M%S)

# Backups go outside ~/.claude/skills so Claude Code never loads a stale copy as a duplicate skill.
link() {
  if [ -e "$2" ] && [ ! -L "$2" ]; then
    mkdir -p "$backups"
    mv "$2" "$backups/${2:t}"
    echo "Backed up $2 to $backups/${2:t}"
  fi
  ln -sfn "$1" "$2"
}

mkdir -p ~/.claude/skills ~/.agents/skills ~/.codex
link "$repo/AGENTS.md" ~/.claude/AGENTS.md
link "$repo/claude/CLAUDE.md" ~/.claude/CLAUDE.md
link ~/.claude/AGENTS.md ~/.codex/AGENTS.md
[ -e ~/.claude/AGENTS.local.md ] || echo '# This machine only' > ~/.claude/AGENTS.local.md
link "$repo/claude/statusline.sh" ~/.claude/statusline.sh
for skill in "$repo"/skills/*(N/); do
  link "$skill" ~/.claude/skills/${skill:t}
  # Codex and other agents that follow the shared convention read ~/.agents/skills.
  link "$skill" ~/.agents/skills/${skill:t}
done

while read -r name source; do
  [[ -z $name || $name == \#* || -d ~/.agents/skills/$name ]] && continue
  echo "Installing third-party skill $name from $source"
  npx -y skills add $source --skill $name --global --agent claude-code codex --yes </dev/null >/dev/null 2>&1 \
    || echo "Could not install $name; run: npx skills add $source --skill $name --global"
done < "$repo/third-party-skills.txt"

# Last, because it exits non-zero when something needs attention.
zsh "$repo/machine.sh"
