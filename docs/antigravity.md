# Antigravity CLI Setup

## Setup

Paste into Antigravity CLI (`agy`) — or follow the steps manually:

```
Prerequisites: Python 3.10+ (CI uses 3.12), available as python3.

1. Download https://github.com/DefaultPerson/my-ai-setup to ~/projects/misc/my-ai-setup.
2. Create ~/.gemini/antigravity-cli/hooks/ and ~/.gemini/config/skills/ if absent.
   Install the guard, adapter and status line from the downloaded directory:
   install -m 0644 ~/projects/misc/my-ai-setup/.claude/hooks/guard.py ~/.gemini/antigravity-cli/hooks/guard.py
   install -m 0644 ~/projects/misc/my-ai-setup/.gemini/antigravity-cli/hooks/guard_adapter.py ~/.gemini/antigravity-cli/hooks/guard_adapter.py
   cp ~/projects/misc/my-ai-setup/.gemini/antigravity-cli/hooks/status_adapter.py ~/.gemini/antigravity-cli/hooks/status_adapter.py
   cp ~/projects/misc/my-ai-setup/.gemini/antigravity-cli/hooks/statusline.py ~/.gemini/antigravity-cli/hooks/statusline.py
   (Or symlink ~/.gemini/antigravity-cli/hooks/guard.py -> ~/.claude/hooks/guard.py if Claude Code is also installed.)
3. Merge the PreToolUse entry from .gemini/config/hooks.json into ~/.gemini/config/hooks.json.
   Preserve unrelated hooks; set GUARD_PROTECTED_UNITS=<units> in the command if this host has protected systemd units.
4. Merge statusLine from .gemini/antigravity-cli/settings.example.json into ~/.gemini/antigravity-cli/settings.json.
   Preserve existing settings and trustedWorkspaces.
5. Register both skill sources in ~/.gemini/config/skills.json, or copy the same directories into ~/.gemini/config/skills/:
   {"entries": [
     {"path": "<repo>/.gemini/config/skills", "include_only": ["audit", "babysit", "ui-polish"]},
     {"path": "<repo>/.codex/skills", "include_only": ["grill-me", "optimize", "repo-maintain", "simplify"]}
   ]}
   # <repo> is the absolute path of ~/projects/misc/my-ai-setup; keep include_only, the other Codex skills are Codex-specific
   Antigravity CLI 1.5.16+ also discovers cross-tool skills from ~/.agents/skills/.
6. Optionally symlink or copy AGENTS.md to ~/.gemini/AGENTS.md — author's coding style and rules.
   # machine-specific rules go in ~/.gemini/config/rules/<name>.md with YAML frontmatter (trigger: always_on);
   # put the agent tiers there: cheapest `flash_lite`, middle `Gemini Helium (Low/Medium/High)`, top `inherit`
7. Start a fresh session and verify everything installed from config works:
   - Check `/skills` (including `/simplify`) and that the status line renders.
   - Test `~/.gemini/antigravity-cli/hooks/guard_adapter.py` directly with representative PreToolUse JSON: harmless input must return allow and a protected operation deny.
   - Test `~/.gemini/antigravity-cli/hooks/status_adapter.py` on sample JSON (exit 0, non-empty output).
8. Keep ~/projects/misc/my-ai-setup: guard updates use this source path.
```

See README for skill descriptions and their prerequisites. Invoke skills by their plain names, for example `/ui-polish` or `/grill-me`.

**Key differences from Claude Code:**
- Config: `~/.gemini/antigravity-cli/settings.json` for CLI preferences and `statusLine`, `~/.gemini/config/hooks.json` for hooks, `~/.gemini/config/mcp_config.json` for MCP servers
- Instructions: `~/.gemini/AGENTS.md` (or `GEMINI.md`)
- Status line: `status_adapter.py` translates Antigravity JSON (compaction-aligned `used_percentage`, live `current_usage` tokens without cumulative leakage, native `model.quota_bucket`, contextual mode/approval/subagent badges) into `statusline.py`. Inside Herdr (`HC_TERMINAL_ID` set), it syncs Gemini quotas to `~/.cache/herdr-app/gemini-usage.json`, hides duplicated weekly quotas, and shows `folder › branch` only when the checkout moved outside `project_dir`; set `STATUSLINE_MODE=standalone|herdr` to override. Keep `usageIndicators` empty to avoid duplicating the context bar.
- Skills: `~/.gemini/config/skills/` and `~/.gemini/config/skills.json` (plus `~/.agents/skills/` in CLI `1.5.16+`)
