---
name: checkout
description: Use when the user asks for a daily commit summary, end-of-day recap, or invokes /checkout. Generates a concise bulleted changelog from today's git commits. Accepts tuning args for simplicity, generalization, and item count.
---

# Checkout

Summarize today's git commits into a tight bulleted changelog.

## Arguments

The user may pass tuning args after `/checkout`. All are optional — if omitted, use defaults.

### Intensity dials (0–10)
- `s=<0-10>` — **simplicity**. 0 = verbose/technical, 10 = minimal plain language. Default: `5`.
- `g=<0-10>` — **generalization**. 0 = specific file/feature names, 10 = abstract themes only. Default: `5`.

### Item count
- `n=<int>` or `n=<min>-<max>` — target bullet count or range. Default: `4-7`.

### Short codes (override count, shorthand for common asks)
- `shorten` or `-` — condense further; halve current count, floor 2
- `broaden` or `+` — expand detail; raise count by 2, cap 10
- `tiny` — hard-cap at 2 bullets, max simplicity + generalization
- `full` — no cap; one bullet per commit theme

### Parsing

Args arrive as a space-separated string (e.g. `s=8 g=7 n=3` or `tiny` or `shorten g=9`). Parse left to right; later flags win on conflict. If no args given, use defaults.

## Steps

1. Parse args into `{simplicity, generalization, count}`.

2. Get today's commits:
```bash
git log --oneline --after="$(date +%Y-%m-%dT00:00:00)" --before="$(date -v+1d +%Y-%m-%dT00:00:00 2>/dev/null || date -d tomorrow +%Y-%m-%dT00:00:00)" --reverse
```

3. Read each commit message. Group related commits by theme.

4. Write bullets following these rules exactly:
   - all lowercase, no capitalization anywhere
   - replace every instance of the word "and" with `+`
   - each bullet starts with `- `
   - no period at end of bullets
   - bullet count respects the parsed `count` value (or range)
   - word limit per bullet: `max(6, 24 - 2*simplicity)` words — higher simplicity = shorter bullets
   - language register scales with `generalization`:
     - 0–3: include specific feature/component/file names where they clarify
     - 4–6: describe what was done without naming internals
     - 7–10: abstract themes only, no feature names, no technical terms
   - group related commits when `count` is low or `generalization` is high
   - if commit count is below target floor, split themes to reach it

5. Output the bullets directly — no preamble, no header, no explanation.

## Example Outputs

**Default (`/checkout`, s=5 g=5 n=4-7):**
```
- autosave system with localstorage recovery + server sync
- code editor isolation with explicit apply-to-canvas workflow
- shareable preview urls for stakeholder review
- seo panel with ai-suggested meta titles + schema injection
- deploy pipeline injects structured data automatically
```

**`/checkout s=8 g=7 n=3`:**
```
- persistent editing with reliable recovery
- isolated editor flow + review sharing
- smarter seo + deploy automation
```

**`/checkout tiny`:**
```
- tightened editor reliability + review flow
- smarter seo + deploy automation
```

**`/checkout full s=2 g=2`:**
```
- autosave writes to localstorage every 30s + syncs to server on idle
- editor renders in isolated iframe, changes apply only on explicit action
- preview urls are signed + expire after 7 days
- seo panel suggests meta titles via ai, injects json-ld schema
- deploy pipeline runs schema validator before push
- fixed race condition in autosave debounce
```
