#!/bin/zsh
# Wires memory-vault into a project on this machine: creates the vault if missing, registers the
# Claude Code hooks in <repo>/.claude/settings.local.json, and installs the git post-merge hook.
#   zsh install.sh <path-to-dash-repo>    Safe to re-run.
set -e
skill=${0:A:h}
[ -n "$1" ] || { echo "usage: zsh install.sh <path-to-dash-repo>"; exit 1; }
repo=$1
repo=${repo:A}
[ -d $repo/.git ] || { echo "$repo is not a git repository"; exit 1; }

vault=$(DASH_REPO=$repo node -e "import('$skill/scripts/lib.mjs').then(m => console.log(m.DEFAULT_VAULT))")
if [ ! -d $vault/.git ]; then
  mkdir -p $vault/global $vault/branches $vault/archive
  git -C $vault init -q
  echo "Created vault at $vault"
fi

run="DASH_REPO=${(q)repo} node $skill/hooks"
settings=$repo/.claude/settings.local.json
mkdir -p $repo/.claude
[ -f $settings ] || echo '{}' > $settings
tmp=$(mktemp)
jq --arg run $run '
  def ours: .hooks | any(.command | contains("memory-vault/hooks/"));
  def put($event; $entry): .hooks[$event] = ([(.hooks[$event] // [])[] | select(ours | not)] + [$entry]);
  put("SessionStart"; {hooks: [{type: "command", command: "\($run)/session-start.mjs"}]})
  | put("PostToolUse"; {matcher: "Write|Edit", hooks: [{type: "command", command: "\($run)/post-write-sync.mjs"}]})
  | put("Stop"; {hooks: [{type: "command", command: "\($run)/stop-sync.mjs"}]})
' $settings > $tmp && mv $tmp $settings
echo "Registered hooks in $settings"

post_merge=$repo/.git/hooks/post-merge
if [ -f $post_merge ] && ! grep -q 'memory-vault/hooks/post-merge.mjs' $post_merge; then
  mv $post_merge $post_merge.before-memory-vault
  echo "Moved existing post-merge hook to $post_merge.before-memory-vault"
fi
printf '#!/bin/sh\n%s/post-merge.mjs >/dev/null 2>&1 &\n' "$run" > $post_merge
chmod +x $post_merge
echo "Installed $post_merge"
