#!/bin/bash
# Claude Code Statusline - Comprehensive multi-line with colors
# Reads JSON from stdin, outputs colored multi-line status

input=$(cat)

# Debug: dump raw input to temp file (remove after debugging)
echo "$input" > /tmp/claude-statusline-debug.json

# ── Colors ──
RST='\033[0m'
BOLD='\033[1m'
DIM='\033[2m'
RED='\033[31m'
GRN='\033[32m'
YLW='\033[33m'
BLU='\033[34m'
MAG='\033[35m'
CYN='\033[36m'
BRED='\033[1;31m'
BGRN='\033[1;32m'
BYLW='\033[1;33m'
BCYN='\033[1;36m'
BMAG='\033[1;35m'
BBLU='\033[1;34m'

# ── Extract all fields in one jq call (unit separator avoids tab-collapse) ──
IFS=$'\x1f' read -r model model_id cwd version vim_mode agent_name \
	ctx_size used_pct total_in total_out cache_read cache_write \
	exceeds cost dur_ms api_dur_ms lines_add lines_rm \
<<< "$(echo "$input" | jq -r '[
  (.model.display_name // "?"),
  (.model.id // ""),
  (.workspace.current_dir // ""),
  (.version // ""),
  (.vim.mode // ""),
  (.agent.name // ""),
  (.context_window.context_window_size // 0),
  (.context_window.used_percentage // 0),
  (.context_window.total_input_tokens // 0),
  (.context_window.total_output_tokens // 0),
  (.context_window.current_usage.cache_read_input_tokens // 0),
  (.context_window.current_usage.cache_creation_input_tokens // 0),
  (.exceeds_200k_tokens // false),
  (.cost.total_cost_usd // 0),
  (.cost.total_duration_ms // 0),
  (.cost.total_api_duration_ms // 0),
  (.cost.total_lines_added // 0),
  (.cost.total_lines_removed // 0)
] | map(tostring) | join("\u001f")')" || true

# ── Git branch ──
branch=""
[ -n "$cwd" ] && branch=$(cd "$cwd" 2>/dev/null && git -c core.useBuiltinFSMonitor=false branch --show-current 2>/dev/null)

# ── Helpers ──
fmt_k() {
	awk "BEGIN { v=$1; if (v >= 1000000) printf \"%.1fM\", v/1000000; else if (v >= 1000) printf \"%.1fk\", v/1000; else printf \"%d\", v }"
}

fmt_dur() {
	local ms=$1
	local s=$((ms / 1000))
	local m=$((s / 60))
	local sec=$((s % 60))
	if [ $m -gt 0 ]; then
		printf "%dm %ds" $m $sec
	else
		printf "%ds" $sec
	fi
}

# ── Computed values ──
short_cwd="${cwd/#$HOME/~}"
total_in_f=$(fmt_k "$total_in")
total_out_f=$(fmt_k "$total_out")
cache_read_f=$(fmt_k "$cache_read")
cache_write_f=$(fmt_k "$cache_write")
ctx_size_f=$(fmt_k "$ctx_size")
dur_fmt=$(fmt_dur "$dur_ms")
api_dur_fmt=$(fmt_dur "$api_dur_ms")

# ── Context bar (12 chars wide, color by usage) ──
bar_width=12
used_int=$(printf "%.0f" "$used_pct" 2>/dev/null || echo 0)
filled=$((used_int * bar_width / 100))
[ "$filled" -gt "$bar_width" ] && filled=$bar_width
empty=$((bar_width - filled))

if [ "$used_int" -ge 80 ]; then
	BAR_CLR=$RED
elif [ "$used_int" -ge 50 ]; then
	BAR_CLR=$YLW
else
	BAR_CLR=$GRN
fi

bar="${BAR_CLR}"
for ((i=0; i<filled; i++)); do bar+="█"; done
bar+="${DIM}"
for ((i=0; i<empty; i++)); do bar+="░"; done
bar+="${RST}"

# ── Cost color (green < $1, yellow $1-5, red > $5) ──
cost_cent=$(awk "BEGIN { printf \"%.0f\", $cost * 100 }")
if [ "$cost_cent" -ge 500 ]; then
	COST_CLR=$RED
elif [ "$cost_cent" -ge 100 ]; then
	COST_CLR=$YLW
else
	COST_CLR=$GRN
fi

# ═══════════════════════════════════════════════════════════
# LINE 1: Model │ Branch │ Dir │ Version │ Vim │ Agent
# ═══════════════════════════════════════════════════════════
printf '%b' "${BCYN}${model}${RST}"
[ -n "$model_id" ] && printf '%b' " ${DIM}(${model_id})${RST}"
[ -n "$branch" ] && printf '%b' " ${DIM}│${RST} ${BGRN}${branch}${RST}"
printf '%b' " ${DIM}│${RST} ${short_cwd}"
[ -n "$version" ] && printf '%b' " ${DIM}│ v${version}${RST}"
[ -n "$vim_mode" ] && printf '%b' " ${DIM}│${RST} ${BMAG}VIM:${vim_mode}${RST}"
[ -n "$agent_name" ] && printf '%b' " ${DIM}│${RST} ${BYLW}Agent:${agent_name}${RST}"

# ═══════════════════════════════════════════════════════════
# LINE 2: Context bar │ Tokens │ Cache │ Cost │ Time │ Lines
# ═══════════════════════════════════════════════════════════
printf '\n'
printf '%b' "${bar} ${BAR_CLR}${used_int}%${RST} ${DIM}of ${ctx_size_f}${RST}"
printf '%b' " ${DIM}│${RST} ${CYN}In${RST} ${total_in_f} ${CYN}Out${RST} ${total_out_f}"
if [ "$cache_read" != "0" ] || [ "$cache_write" != "0" ]; then
	printf '%b' " ${DIM}│${RST} ${MAG}Cache${RST} ${DIM}R:${RST}${cache_read_f} ${DIM}W:${RST}${cache_write_f}"
fi
printf '%b' " ${DIM}│${RST} ${COST_CLR}\$$(printf '%.2f' "$cost")${RST}"
printf '%b' " ${DIM}│${RST} ${BLU}${dur_fmt}${RST} ${DIM}(API ${api_dur_fmt})${RST}"
printf '%b' " ${DIM}│${RST} ${BGRN}+${lines_add}${RST} ${BRED}-${lines_rm}${RST}"
[ "$exceeds" = "true" ] && printf '%b' " ${BRED} [>200k!]${RST}"

exit 0