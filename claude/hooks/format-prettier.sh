#!/bin/zsh
# PostToolUse hook: formats an edited JS/TS file with the globally installed prettier.
# It never runs a project's own node_modules copy, which a cloned repo could replace.
file=$(jq -r '.tool_input.file_path // .tool_response.filePath // empty')
[[ $file == *.(ts|tsx|js|jsx|mjs|cjs) ]] || exit 0
prettier=$(command -v prettier) || exit 0
[[ $prettier == */node_modules/.bin/* ]] && exit 0
$prettier --write -- $file >/dev/null 2>&1
exit 0
