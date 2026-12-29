# Codex CLI Setup

## Setup

Paste into Codex — or follow the steps manually:

```
Prerequisites: Python 3.10+ (CI uses 3.12), available as python3.

1. Download https://github.com/DefaultPerson/my-ai-setup to ~/projects/misc/my-ai-setup.
2. Create ~/.codex/hooks/ if absent. Install the guard shared by all three clients from the downloaded directory:
   install -m 0644 ~/projects/misc/my-ai-setup/.claude/hooks/guard.py ~/.codex/hooks/guard.py
   Preserve unrelated hook files.
3. Merge the PreToolUse entry from .codex/hooks.json into ~/.codex/hooks.json:
   matcher Bash|apply_patch, command python3 "$HOME/.codex/hooks/guard.py".
   Create the file if absent; preserve existing hooks, including agent integrations,
   and do not duplicate a matching entry.
4. Copy the desired directories from .codex/skills/ into ~/.codex/skills/.
   Include each skill's scripts and metadata; preserve unrelated skills. No plugin is needed.
5. Merge desired preferences from .codex/config.toml.sample into ~/.codex/config.toml
   and copy .codex/themes/claude-warm.tmTheme into ~/.codex/themes/;
   create the file if absent, preserving existing configuration and MCP servers.
6. Optionally merge AGENTS.md into ~/.codex/AGENTS.md — author's coding style and rules.
7. Optionally add shell aliases (see below).
8. Open /hooks in Codex and trust the PreToolUse hook; review it again after changing
   its command, matcher or timeout.
9. Start a fresh session and verify everything installed from config works:
   - Test `~/.codex/hooks/guard.py` directly with representative PreToolUse JSON without executing tools: harmless input must allow and a protected operation must deny.
   - Verify skills load (including `$simplify`) and configure the status line with `/statusline`.
10. Keep ~/projects/misc/my-ai-setup: guard updates use this source path.
```

See README for skill descriptions and their prerequisites. Invoke skills by their plain names, for example `$ui-polish` or `$grill-me`. `babysit` uses current-session events or foreground execution and reports in the same chat; it creates no persistent schedule.

When upgrading, verify the native skills load, then retire `as@as`, the Codex-only installation of `codex@openai-codex`, their unused marketplace sources, and old native `verify-done`/`verify-setup`/`autoresearch`/`repo-context` after checking saved copies. Keep the system `skill-creator`.

Check project `.agents/skills` for old `commit`, `push-and-pr`, `publish` and `repo-context` copies too: ignored files are still discoverable. Copying this setup does not uninstall older hooks, skills or plugins; preserve unrelated installations.

**Key differences from Claude Code:**
- Config: `config.toml` (TOML) instead of `settings.json`
- Instructions: `AGENTS.md` instead of `CLAUDE.md`
- Status line: built-in `/statusline` picker, `tui.status_line` items (`context-used`, `fast-mode`, etc.), custom `.tmTheme` in `~/.codex/themes/`, `tui.terminal_title` (`/title`), and optional MCP providers via `tui.status_line_provider` (Codex 0.180+). Inside Herdr, `current-dir` and `git-branch` can be omitted from `tui.status_line` since the pane header already shows them.
- MCP: configured in `config.toml` `[mcp_servers]` section or via `codex mcp add`

## Shell Aliases

Add to `.bashrc` / `.zshrc`:

```bash
alias cx="codex" cxr="codex resume" cxd="codex --yolo" cxdr="codex resume --yolo"
```
