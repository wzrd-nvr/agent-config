# agent-config

Global instructions and skills for Claude Code and Codex, shared across machines.
Each machine clones this repo to `~/agent-config` and symlinks its config locations into it,
so an edit on one machine reaches the others with `git pull`.

```
AGENTS.md          global agent instructions
claude/            Claude Code base settings, CLAUDE.md, statusline.sh, and hook scripts
catalog.json       every plugin and MCP server a machine can opt into
machine.sh         applies this machine's choices from the catalog
skills/<name>/     custom skills, one folder each
keys.txt           names of the API keys agents expect (never the values)
keys.sh            stores those keys on this machine
third-party-skills.txt  skills installed from other repos with the skills CLI
link.sh            creates the symlinks, then runs machine.sh
ci/check_config.py static checks that CI runs with every test suite (.github/workflows/checks.yml)
```

## Set up a new machine

1. Install the prerequisites:
   - `git` and `gh`, logged in with `gh auth login` (the repo is private)
   - `jq` (`brew install jq` on macOS)
   - Node and npm, for plugins, third-party skills, and prettier
   - Claude Code, logged in. Codex is optional; if it is installed it is configured too.

2. Clone and link. Keep the clone at `~/agent-config`; the scripts and hooks expect that path.

   ```zsh
   git clone https://github.com/wzrd-nvr/agent-config.git ~/agent-config
   zsh ~/agent-config/link.sh
   zsh ~/agent-config/keys.sh
   ```

   `link.sh` links the instructions, skills, and status line, installs the third-party skills and
   base plugins, and installs prettier if it is missing. `keys.sh` asks for each API key with
   hidden input.

3. Choose this machine's tools. Nothing optional is on by default:

   ```zsh
   zsh ~/agent-config/machine.sh profile add docs        # context7
   zsh ~/agent-config/machine.sh profile add browser     # playwright plugin
   zsh ~/agent-config/machine.sh mcp on chrome-devtools  # a standalone MCP server
   zsh ~/agent-config/machine.sh status                  # what is on, undecided, or failing
   ```

   MCP servers left undecided are offered by agents when a task could use them.

4. Optional:
   - Instructions for this machine only go in `~/.claude/AGENTS.local.md`.
   - Settings, plugins, or marketplaces that exist only on this machine (for example a plugin in a
     local folder) go in the `settings` block of `~/.claude/machine.json`; re-run `machine.sh`.
   - For memory-vault, run `zsh ~/.claude/skills/memory-vault/install.sh <path-to-dash-repo>` once
     to create the vault and register its hooks. Vault notes stay on each machine.
   - To push from this machine, set the repo's commit email to your GitHub noreply address:
     `git -C ~/agent-config config user.email <id>+<user>@users.noreply.github.com`.

5. Restart Claude Code and Codex.

After a `git pull`, run `zsh ~/agent-config/machine.sh` to apply catalog or settings changes.
Edits to `AGENTS.md` and skills apply without it, because those are symlinks. If `link.sh` or
`machine.sh` ends with `NEEDS ATTENTION`, each item lists the command that fixes it, and agents
mention them at the start of the next session.

Third-party skills listed in `third-party-skills.txt` are installed by `link.sh` with the `skills`
CLI into `~/.agents/skills`, linked for Claude Code and Codex. Add a line there to share another.

`link.sh` points these at the repo:

```
~/.claude/AGENTS.md      -> ~/agent-config/AGENTS.md
~/.claude/CLAUDE.md      -> ~/agent-config/claude/CLAUDE.md
~/.codex/AGENTS.md       -> ~/.claude/AGENTS.md
~/.claude/statusline.sh  -> ~/agent-config/claude/statusline.sh
~/.claude/skills/<name>  -> ~/agent-config/skills/<name>
~/.agents/skills/<name>  -> ~/agent-config/skills/<name>   (Codex and other agents)
```

`claude/CLAUDE.md` imports the shared `AGENTS.md`, then the generated
`~/.claude/machine-context.md` (see below), then `~/.claude/AGENTS.local.md`. The local
file holds instructions for this machine only and is never committed; `link.sh` creates it empty.
It loads last, so it can add to or override the shared instructions. Codex reads only the shared
`AGENTS.md`.

Any real file it would replace is moved to `~/.agent-config-backups/<timestamp>/`, not deleted. Merge anything
useful from a backup into the repo, then delete the backup.

## Plugins and MCP servers per machine

Not every machine needs the same tools. `catalog.json` lists every optional plugin (with tags)
and every MCP server (with a description and default values for its variables). Each machine
records its own choices in `~/.claude/machine.json`, which is never committed:

```json
{
  "profiles": ["vercel", "docs"],
  "plugins": { "sentry@claude-plugins-official": true },
  "mcp": { "chrome-devtools": { "enabled": true, "vars": { "CHROME_DEBUG_URL": "http://127.0.0.1:9333" } } },
  "settings": { "autoMode": { "environment": ["..."] } }
}
```

- `profiles` enables every catalog plugin carrying one of those tags; `plugins` overrides single ones.
- `mcp` holds a decision per server: `true`, `false`, or missing (undecided). `vars` fill in
  `${NAME}` placeholders in the catalog config; anything left unfilled is read from the environment
  when the server starts, which is where API keys from `keys.sh` belong.
- `settings` is merged over `claude/settings.base.json` for settings that belong to this machine only.

`machine.sh` writes `~/.claude/settings.json` from the base settings plus those choices, installs
any enabled plugin that is missing (adding its marketplace first), adds or removes the chosen MCP
servers in both Claude Code and Codex, installs prettier globally for the format hook if it is
missing, and writes `~/.claude/machine-context.md`. That file tells
agents which servers are enabled, which are undecided (agents ask before enabling one when a task
needs it), and anything that failed. Failures are also printed, and the script exits non-zero.

`~/.claude/settings.json` is generated, so changes made from inside Claude Code (for example
`/config`) last only until the next sync. Put lasting changes in the base settings or in
`machine.json`.

| Task | Command |
| --- | --- |
| Apply choices after `git pull` | `zsh ~/agent-config/machine.sh` |
| See what is enabled, undecided, or failing | `zsh ~/agent-config/machine.sh status` |
| Enable an MCP server here | `zsh ~/agent-config/machine.sh mcp on chrome-devtools [VAR=value]` |
| Never use an MCP server here | `zsh ~/agent-config/machine.sh mcp off NAME` |
| Let agents ask about it again | `zsh ~/agent-config/machine.sh mcp ask NAME` |
| Select plugins by tag | `zsh ~/agent-config/machine.sh profile add vercel` |
| Override one plugin | `zsh ~/agent-config/machine.sh plugin on\|off\|default ID` |

To offer a new plugin or MCP server to every machine, add it to `catalog.json` and commit.

## API keys

Keys live only on each machine, in `~/.agent-keys` (readable only by you), which `~/.zshrc`
sources. `keys.txt` in this repo lists which keys exist and where to get them, so every machine
asks for the same set.

`keys.sh` asks for each listed key the machine doesn't have yet. Input is hidden and never
reaches your shell history. If a key is already exported in the current shell, it is copied
without asking.

| Task | Command |
| --- | --- |
| Set up keys on a new machine | `zsh ~/agent-config/keys.sh` |
| Rotate a key | `zsh ~/agent-config/keys.sh TYPESAFE_API_KEY` |
| Add a new kind of key | Add a line to `keys.txt`, commit, then run `keys.sh` on each machine |
| Check a key without printing it | `source ~/.agent-keys; echo ${#TYPESAFE_API_KEY}` |

Never commit a key value, `.agent-keys`, or any `.env` file. If a key is exposed anywhere,
revoke it with its provider and run `keys.sh NAME` with a new one.
