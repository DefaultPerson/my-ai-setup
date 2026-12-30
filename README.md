# my-ai-setup

Shared setup for [Claude Code](https://code.claude.com/docs), [OpenAI Codex CLI](https://developers.openai.com/codex/cli) and [Antigravity CLI](https://antigravity.google/docs/cli/reference).

## Features

- **Guard** — blocks selected destructive commands and credential reads with a reason (with a `PreToolUse` adapter for Antigravity).
- **Status line** — Claude Code and Antigravity CLI scripts with compaction-aligned context bar (`%` + live tokens), cost, contextual badges, weekly limits with reset countdown (automatically compacting and syncing usage caches inside Herdr); Codex uses its built-in status line with a shared `claude-warm` theme.

## Skills

Native skill folders, without a plugin or marketplace. Claude / Antigravity: `/name`; Codex: `$name`.

- **grill-me** — stress-test a plan through questions ordered by their dependencies, before implementation; also invoked automatically when you ask to be grilled.
- **ui-polish** — autonomously polish a UI to a target score: screenshots, scored reviews from two model families, fixes and real user-flow checks.
- **babysit** — watch journald, `docker logs` or a log file through a `grep | awk` dedup filter for the session; make authorized fixes and report here; also invoked automatically when you ask to keep an eye on something running.
- **repo-maintain** — address security findings, PR/MR feedback and failing CI within the authorized scope; waits for CI and merges only through an explicit merge gate; also invoked automatically for alerts, review comments and red PRs.
- **audit** — audit an app for performance, security and reliability: pick what matters for this software, go deep on the riskiest areas, skip the rest with reasons; report only by default.
- **optimize** — empirically optimize latency, throughput, memory, CPU, DB/storage size, build time or cost using isolated real-data sandboxes, dominant-contributor breakdowns, usage evidence and controlled before/after experiments; also invoked automatically when asked to optimize, speed up, shrink or cut cost.
- **simplify** *(Codex and Antigravity only; Claude Code has built-in `/simplify`)* — three-lens pre-commit cleanup (code reuse, quality, efficiency) on recent `git diff` without changing behavior.

## Prerequisites

- Hooks: Python 3.10+; Claude's hook runner also uses `uv`.
- `repo-maintain`: authenticated host API/CLI access.
- `babysit`: a log source (`journalctl`, `docker logs` over ssh, `tail -F`), `grep` and `awk`. Claude Code runs the pipeline under its `Monitor` tool; Codex and Antigravity run it in timed foreground slices. Reports stay in the current chat, and monitoring ends with the session/deadline.
- `ui-polish`: a runnable UI, `agent-browser` for screenshots and flows, and a second CLI from a different model family (`codex` from Claude, `claude` from Codex or Gemini-backed Antigravity, `codex` from Claude-backed Antigravity).
- `audit`: network access to raw.githubusercontent.com and api.github.com for the pinned references; load and scan tools (`k6`/`oha`/`wrk`, `py-spy`, `pprof`, `govulncheck`, `pip-audit`, `npm audit`, `gitleaks`) are used only when installed.

`babysit` is available in all three clients and creates no persistent schedule.

## Setup

- [Claude Code setup](docs/claude-code.md)
- [Codex CLI setup](docs/codex.md)
- [Antigravity CLI setup](docs/antigravity.md)

## Recommendations

- **Development** — [Herdr](https://github.com/herdrdev/herdr) and [T3 Code](https://github.com/pingdotgg/t3code).
- **Remote** — [Herdrgram](https://github.com/DefaultPerson/herdrgram) and [T3 Code Remote](https://github.com/pingdotgg/t3code/blob/main/docs/user/remote-access.md).

## License

MIT
