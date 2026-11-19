#!/bin/zsh
# Applies this machine's plugin and MCP choices on top of the shared repo config.
#   machine.sh                          sync everything (also run by link.sh)
#   machine.sh status                   show what is enabled, undecided, and flagged
#   machine.sh mcp on NAME [VAR=value]  enable an MCP server here, optionally setting its vars
#   machine.sh mcp off NAME             turn an MCP server off here and stop suggesting it
#   machine.sh mcp ask NAME             forget the decision, so agents ask again when relevant
#   machine.sh plugin on|off|default ID override one plugin; default goes back to the profiles
#   machine.sh profile add|rm TAG       select plugins by catalog tag
set -e
repo=${0:A:h}
catalog=$repo/catalog.json
base=$repo/claude/settings.base.json
machine=~/.claude/machine.json
settings=~/.claude/settings.json
context=~/.claude/machine-context.md
flagged=()

edit_machine() {
  local tmp=$(mktemp)
  jq "$@" $machine > $tmp && mv $tmp $machine
}

require_in_catalog() {
  jq -e --arg kind $1 --arg name $2 '.[$kind] | has($name)' $catalog >/dev/null \
    || { echo "$2 is not in catalog.json ($1). Add it there first."; exit 1; }
}

# jq definitions shared by every query below. $m is machine.json, $c is catalog.json.
defs='
  def plugin_on($m): .key as $id
    | if ($m.plugins | has($id)) then $m.plugins[$id]
      else any(.value.tags[]; . as $t | $m.profiles | index($t)) end;
  def vars($m; $name):
    {HOME: env.HOME} + ($cc[0].mcp[$name].vars // {}) + ($m.mcp[$name].vars // {});
  def fill($vars): walk(if type == "string"
    then reduce ($vars | to_entries[]) as $v (.; gsub("\\$\\{" + $v.key + "\\}"; $v.value))
    else . end);
  def server_config($m; $name): $cc[0].mcp[$name].config | fill(vars($m; $name));
  def mcp_state($m; $name): $m.mcp[$name].enabled;
'

query() {
  jq -n -r --slurpfile mm $machine --slurpfile cc $catalog --slurpfile bb $base \
    "$defs \$mm[0] as \$m | \$cc[0] as \$c | \$bb[0] as \$b | $1"
}

write_settings() {
  local tmp=$(mktemp)
  query '
    ($c.plugins | to_entries | map({key, value: plugin_on($m)}) | from_entries) as $choice
    | ($c.plugins | to_entries | map(select(plugin_on($m) and .value.marketplace))
        | map({key: (.key | split("@")[1]), value: (.value.marketplace | fill({HOME: env.HOME}))})
        | from_entries) as $markets
    | $b * {enabledPlugins: $choice, extraKnownMarketplaces: $markets} * ($m.settings // {})
  ' > $tmp
  [ -L $settings ] && rm $settings
  mv $tmp $settings
}

install_plugins() {
  local installed=~/.claude/plugins/installed_plugins.json known=~/.claude/plugins/known_marketplaces.json
  local id market source
  for id in $(jq -r '.enabledPlugins | to_entries[] | select(.value) | .key' $settings); do
    jq -e --arg id $id '.plugins | has($id)' $installed >/dev/null 2>&1 && continue
    market=${id#*@}
    if ! jq -e --arg m $market 'has($m)' $known >/dev/null 2>&1; then
      source=$(jq -r --arg m $market '
        if $m == "claude-plugins-official" then "anthropics/claude-plugins-official"
        else .extraKnownMarketplaces[$m].source | .repo // .path // .url // empty end' $settings)
      if [[ -z $source ]] || ! claude plugin marketplace add $source >/dev/null 2>&1; then
        flagged+=("Plugin $id: marketplace $market could not be added${source:+ from $source}")
        continue
      fi
    fi
    echo "Installing plugin $id"
    claude plugin install $id --scope user >/dev/null 2>&1 \
      || flagged+=("Plugin $id failed to install; run: claude plugin install $id --scope user")
  done
}

sync_claude_mcp() {
  local name state want have
  for name in $(jq -r '.mcp | keys[]' $catalog); do
    state=$(query "mcp_state(\$m; \"$name\")")
    have=$(jq -c --arg n $name '.mcpServers[$n] // empty | if .env == {} then del(.env) else . end' ~/.claude.json)
    if [[ $state == true ]]; then
      want=$(query "server_config(\$m; \"$name\")" | jq -c 'if .env == {} then del(.env) else . end')
      [[ -z $want ]] && { flagged+=("MCP $name: could not build config from catalog.json"); continue; }
      [[ $(jq -S . <<<$want) == $(jq -S . <<<${have:-null}) ]] && continue
      [[ -n $have ]] && claude mcp remove $name -s user >/dev/null
      claude mcp add-json $name $want -s user >/dev/null \
        && echo "Claude: enabled MCP $name" \
        || flagged+=("MCP $name could not be added to Claude Code")
    elif [[ -n $have ]]; then
      claude mcp remove $name -s user >/dev/null && echo "Claude: removed MCP $name"
    fi
  done
}

sync_codex_mcp() {
  command -v codex >/dev/null || return 0
  local name state config have unresolved add_args
  for name in $(jq -r '.mcp | keys[]' $catalog); do
    state=$(query "mcp_state(\$m; \"$name\")")
    have=$(codex mcp get $name --json 2>/dev/null || true)
    if [[ $state != true ]]; then
      [[ -n $have ]] && codex mcp remove $name >/dev/null && echo "Codex: removed MCP $name"
      continue
    fi
    config=$(query "server_config(\$m; \"$name\")")
    unresolved=$(jq -r '[.. | strings | scan("\\$\\{([A-Za-z0-9_]+)\\}")[0]] | unique | join(", ")' <<<$config)
    if [[ -n $unresolved ]]; then
      flagged+=("Codex skipped MCP $name: set $unresolved with machine.sh mcp on $name VAR=value")
      continue
    fi
    if [[ $(jq -r '.type // "stdio"' <<<$config) == stdio ]]; then
      add_args=(${(f)"$(jq -r '(.env // {} | to_entries[] | "--env", "\(.key)=\(.value)"), "--", .command, .args[]?' <<<$config)"})
    else
      add_args=(--url "$(jq -r .url <<<$config)")
    fi
    [[ -n $have ]] && jq -e --argjson want "$config" '
      def shape: if (.type // "stdio") == "stdio" then {command, args: (.args // []), env: (.env // {})} else {url} end;
      (.transport | shape) == ($want | shape)' <<<$have >/dev/null && continue
    [[ -n $have ]] && codex mcp remove $name >/dev/null
    if codex mcp add $name "${add_args[@]}" >/dev/null; then
      [[ -n $have ]] || echo "Codex: enabled MCP $name"
    else
      flagged+=("MCP $name could not be added to Codex")
    fi
  done
}

write_context() {
  {
    echo '# Plugins and MCP servers on this machine'
    echo
    echo 'Generated by `~/agent-config/machine.sh` from `~/agent-config/catalog.json` and'
    echo '`~/.claude/machine.json`. Change those, never this file. New choices load in the next session.'
    echo
    echo "Enabled MCP servers: $(query '[$c.mcp | keys[] | select(mcp_state($m; .) == true)] | join(", ") | if . == "" then "none" else . end')"
    echo
    echo 'Available MCP servers not yet decided on this machine. When a task would clearly benefit from'
    echo 'one, ask the user whether to enable it here. On yes, run `~/agent-config/machine.sh mcp on NAME`;'
    echo 'if they never want it on this machine, run `~/agent-config/machine.sh mcp off NAME`.'
    query '$c.mcp | to_entries[] | select(mcp_state($m; .key) == null) | "- \(.key): \(.value.description)"'
    echo
    echo "Turned off here, do not suggest: $(query '[$c.mcp | keys[] | select(mcp_state($m; .) == false)] | join(", ") | if . == "" then "none" else . end')"
    echo
    echo 'Catalog plugins not enabled here (enable with `~/agent-config/machine.sh plugin on ID`):'
    query '$c.plugins | to_entries[] | select(plugin_on($m) | not) | "- \(.key): \(.value.description)"'
    if (( ${#flagged} )); then
      echo
      echo '## Needs attention'
      echo
      echo 'Tell the user about these at the start of the session, before other work:'
      printf -- '- %s\n' "${flagged[@]}"
    fi
  } > $context
}

sync_all() {
  if [ ! -e $machine ]; then
    if [ -f $settings ] && [ ! -L $settings ]; then
      local backups=~/.agent-config-backups/$(date +%Y%m%d%H%M%S)
      mkdir -p $backups && mv $settings $backups/settings.json
      echo "Backed up $settings to $backups/settings.json"
    fi
    echo '{"profiles": [], "plugins": {}, "mcp": {}, "settings": {}}' > $machine
    echo "Created $machine"
  fi
  write_settings
  install_plugins
  write_settings
  sync_claude_mcp
  sync_codex_mcp
  if ! command -v prettier >/dev/null; then
    echo "Installing prettier globally for the format hook"
    npm install --global prettier >/dev/null 2>&1 \
      || flagged+=("prettier is not installed, so edits are not auto-formatted; run: npm install --global prettier")
  fi
  write_context
  if (( ${#flagged} )); then
    echo
    echo "NEEDS ATTENTION (also shown to agents in $context):"
    printf '  %s\n' "${flagged[@]}"
    exit 1
  fi
  echo "Synced. Restart Claude Code and Codex to pick up changes."
}

case "$1 $2" in
  " "|"sync ") sync_all ;;
  "status ") [ -e $context ] || sync_all; cat $context ;;
  "mcp on")
    require_in_catalog mcp $3
    vars=$(jq -n '$ARGS.positional | map(select(contains("=")) | split("=") | {(.[0]): (.[1:] | join("="))}) | add // {}' --args "${@[4,-1]}")
    edit_machine --arg n $3 --argjson v "$vars" '.mcp[$n].enabled = true | .mcp[$n].vars = ((.mcp[$n].vars // {}) + $v)'
    sync_all ;;
  "mcp off")  require_in_catalog mcp $3; edit_machine --arg n $3 '.mcp[$n].enabled = false'; sync_all ;;
  "mcp ask")  require_in_catalog mcp $3; edit_machine --arg n $3 'del(.mcp[$n].enabled)'; sync_all ;;
  "plugin on"|"plugin off")
    require_in_catalog plugins $3
    edit_machine --arg id $3 --argjson on $([[ $2 == on ]] && echo true || echo false) '.plugins[$id] = $on'
    sync_all ;;
  "plugin default") require_in_catalog plugins $3; edit_machine --arg id $3 'del(.plugins[$id])'; sync_all ;;
  "profile add") edit_machine --arg t $3 '.profiles = (.profiles + [$t] | unique)'; sync_all ;;
  "profile rm")  edit_machine --arg t $3 '.profiles -= [$t]'; sync_all ;;
  *) sed -n '2,9p' $0; exit 1 ;;
esac
