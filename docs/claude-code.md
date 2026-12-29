# Claude Code Setup

## Setup

Paste into Claude Code — or follow the steps manually:

```
Prerequisites: Python 3.10+ (CI uses 3.12), uv.

1. Download https://github.com/DefaultPerson/my-ai-setup to ~/projects/misc/my-ai-setup.
2. Create ~/.claude/hooks/ if absent. Install the guard from the downloaded directory:
   install -m 0644 ~/projects/misc/my-ai-setup/.claude/hooks/guard.py ~/.claude/hooks/guard.py
   Copy .claude/hooks/statusline.py there; preserve unrelated hook files.
3. Copy the desired directories from .claude/skills/ into ~/.claude/skills/.
   Include each skill's scripts and metadata; preserve unrelated skills. No plugin is needed.
4. Merge the needed entries from .claude/settings.example.json into ~/.claude/settings.json:
   the guard PreToolUse and PreSkillShellCommand hooks, statusLine, and relevant preferences. Create the file if absent;
   preserve existing settings and hooks, including agent integrations. Do not duplicate matching entries.
   # onFailure needs Claude Code 2.1.295+, PreSkillShellCommand 2.1.332+. A guard that can't start blocks
   # the matched tools; repair it from the prompt with `! <command>`.
   # Windows: install Git Bash for the hook runner; keep the $HOME paths as they are
5. Optionally merge CLAUDE.md into ~/.claude/CLAUDE.md — author's coding style and rules.
   # machine-specific rules (paths, services, sudo habits) go in ~/.claude/rules/<name>.md, not in CLAUDE.md
6. Optionally add shell aliases (see below).
7. Restart Claude Code and verify everything installed from config works:
   - Check that the status line appears and test `~/.claude/hooks/statusline.py` directly on sample JSON (exit 0, non-empty output).
   - Test `~/.claude/hooks/guard.py` directly with representative PreToolUse JSON without executing tools: harmless input must allow and a protected operation must deny.
   - If LSP plugins are enabled, verify each language server binary is on `PATH` and starts (`--version`).
8. Keep ~/projects/misc/my-ai-setup: guard updates use this source path.
```

See README for skill descriptions and their prerequisites. Invoke skills by their plain names, for example `/ui-polish` or `/grill-me`.

When upgrading, verify the native skills load, then retire `as@as` and its marketplace, `verify-done`, `verify-setup`, `autoresearch`, `repo-context` and the old `grilling` dependency after checking saved copies. Keep one user registration per retained plugin; remove redundant project registrations without deleting shared cache files still in use. `babysit` streams the filter through the `Monitor` tool and reports in the same chat.

Claude's five-hour status line segment is disabled in the script; weekly limits and the reset countdown remain enabled outside Herdr. Inside Herdr (`HC_TERMINAL_ID` set), `statusline.py` syncs quota windows to `~/.cache/herdr-app/claude-usage.json`, hides the duplicated rate-limit segment, and shows `folder › branch` only when the checkout moved outside `project_dir`; set `STATUSLINE_MODE=standalone` or `STATUSLINE_MODE=herdr` to override. On Linux, `statusLine.command` can use `/usr/bin/python3 -I "$HOME/.claude/hooks/statusline.py"` directly instead of `uv run --no-project` (the script uses only the standard library). Copying this setup does not uninstall older hooks, skills or plugins; preserve unrelated installations.

## Shell Aliases

Add to `.bashrc` / `.zshrc`:

```bash
alias cc="claude" ccr="claude --resume" ccd="claude --dangerously-skip-permissions" ccdr="claude --dangerously-skip-permissions --resume"
```
