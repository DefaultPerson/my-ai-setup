#!/usr/bin/env python3
"""Claude Code status line: dir >> branch >> model >> effort >> rate limits >> context >> cold cache >> cost"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

# Force UTF-8 stdout so the accent rail (▌), arrow separator (›) and ⚠ marker
# don't crash print() on consoles whose default encoding isn't UTF-8
# (e.g. Windows cp1251); errors='replace' as a last-resort safety net.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

# Traffic-light colors — Claude-branded (warm earth)
GREEN = "\033[38;2;110;176;90m"    # leaf  #6eb05a
YELLOW = "\033[38;2;224;164;88m"   # amber #e0a458
RED = "\033[38;2;192;57;43m"       # brick #c0392b

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def visible_len(s: str) -> int:
    """Length of string ignoring ANSI color codes (for width-aware layout)."""
    return len(ANSI_RE.sub("", s))


def get_repo(cwd: str) -> tuple[str, str]:
    """Root and branch of the git checkout that contains cwd."""
    try:
        result = subprocess.run(
            ["git", "-C", cwd, "rev-parse", "--show-toplevel", "--abbrev-ref", "HEAD"],
            capture_output=True, text=True, timeout=1, check=True
        )
        root, branch = result.stdout.splitlines()
        return root, branch
    except Exception:
        return "", ""


def format_bar(pct: float, width: int = 7) -> tuple[str, str]:
    """Build colored progress bar: [####---]"""
    filled = round(pct / 100 * width)
    if pct > 0 and filled == 0:
        filled = 1
    filled = max(0, min(filled, width))

    if pct < 50:
        color = GREEN
    elif pct < 80:
        color = YELLOW
    else:
        color = RED

    D = "\033[2m"   # dim
    R = "\033[0m"   # reset
    bar_filled = "#" * filled
    bar_empty = "-" * (width - filled)
    return f"{color}[{bar_filled}{D}{bar_empty}{R}{color}]{R}", color


def fmt_left(resets_at: float) -> str:
    """Time left until a rate-limit window resets: '6d23h', '4h', or '40m'."""
    left = max(0, round(resets_at - time.time()))
    if left >= 86400:
        days, rem = divmod(left, 86400)
        hours = rem // 3600
        return f"{days}d{hours}h" if hours else f"{days}d"
    return f"{left // 3600}h" if left >= 3600 else f"{left // 60}m"


def main():
    try:
        raw = sys.stdin.read()
        data = json.loads(raw)
    except Exception:
        print("⚠ parse error")
        return

    # Debug: dump input to file (set DEBUG_STATUSLINE=1)
    if os.getenv("DEBUG_STATUSLINE"):
        debug_path = Path(tempfile.gettempdir()) / "claude-statusline-debug.json"
        debug_path.write_text(json.dumps(data, indent=2, default=str))

    workspace = data.get("workspace", {})
    project_dir = workspace.get("project_dir", "")
    model = data.get("model", {}).get("display_name", "?")
    # The session can move to another worktree or repo, so ask git about the current dir.
    root, branch = get_repo(workspace.get("current_dir") or project_dir)

    # Context info — prefer new API fields, fallback to context_window
    ctx_window = data.get("context_window", {})
    pct = ctx_window.get("used_percentage")

    # Subscription rate limits; the five-hour display is disabled by preference.
    rate_limits = data.get("rate_limits") or {}
    # five_hour = rate_limits.get("five_hour", {})
    seven_day = rate_limits.get("seven_day") or {}

    # Project folder name, or the current checkout's when the project is outside it
    moved = root and not Path(project_dir).resolve().is_relative_to(root)
    folder = Path(root if moved else project_dir).name

    # ANSI colors — Claude-branded palette (warm earth)
    D = "\033[2m"   # dim
    R = "\033[0m"   # reset
    SEP = f" {D}›{R} "
    FOLDER = "\033[38;2;235;219;188m"  # manilla cream
    BRANCH = "\033[38;2;212;162;127m"  # kraft tan
    CL = "\033[38;2;217;119;87m"       # claude coral (model)
    EFFORT = "\033[38;2;156;142;126m"  # warm taupe
    MONEY = "\033[38;2;201;169;79m"    # muted gold — session $ (API-equivalent)

    # Line 1: dir > branch
    line1 = []

    if folder:
        line1.append(f"{FOLDER}{folder}{R}")

    if branch:
        line1.append(f"{BRANCH}{branch}{R}")

    # Line 2: model > effort > rate limits > context > cold cache > cost
    line2 = []

    # Effort level (JSON field since v2.1.119)
    effort = data.get("effort", {}).get("level")
    if effort:
        model = model.split(" (")[0]  # "Opus 4.8 (1M context)" / "Gemini 4 Neon (XHigh)" → base
    else:
        model = re.sub(r"\s*\([^)]*context[^)]*\)$", "", model, flags=re.IGNORECASE)
    line2.append(f"{CL}{model}{R}")

    if effort:
        line2.append(f"{EFFORT}{effort}{R}")

    # Weekly usage and time left to reset; omit missing windows and countdowns.
    windows = (seven_day,)
    # windows = (five_hour, seven_day)  # Restore both windows and their countdowns.
    windows = tuple(w for w in windows if w.get("used_percentage") is not None)
    pcts = [w.get("used_percentage") for w in windows]
    if pcts:
        worst = max(pcts)
        if worst < 50:
            rl_color = GREEN
        elif worst < 80:
            rl_color = YELLOW
        else:
            rl_color = RED
        rl_text = "/".join(f"{p:.0f}%" for p in pcts)
        left = "/".join(fmt_left(w["resets_at"]) for w in windows if w.get("resets_at"))
        countdown = f" {D}({left}){R}" if left else ""
        line2.append(f"{rl_color}{rl_text}{R}{countdown}")

    # Context bar — bar + tokens in context, in k (e.g. [####---] 133k)
    if pct is not None:
        bar, color = format_bar(pct)
        tokens = ctx_window.get("total_input_tokens") or 0
        line2.append(f"{bar} {color}{tokens / 1000:.0f}k{R}")

    # Cold prompt cache: tokens the next request writes again; small contexts are cheap
    cache = data.get("prompt_cache") or {}
    recache = cache.get("recache_tokens_if_cold") or 0
    if cache.get("warm") is False and recache > 100_000:
        line2.append(f"{YELLOW}cold {recache / 1000:.0f}k{R}")

    # Session cost — Claude Code's API-equivalent estimate (cost.total_cost_usd:
    # tokens incl. cache × model list price). Phantom money on a subscription;
    # shown only when populated & non-zero so it no-ops if absent.
    cost_usd = data.get("cost", {}).get("total_cost_usd")
    if cost_usd:
        line2.append(f"{MONEY}${cost_usd:.2f}{R}")

    # Accent marker (coral) on each line + adaptive: one line if it fits, else two.
    # Claude Code cuts a line that isn't at least 4 columns narrower than the terminal.
    MARK = f"{CL}▌{R} "
    one_line = MARK + SEP.join(line1 + line2)
    cols = int(os.environ.get("COLUMNS") or 0)
    if cols and visible_len(one_line) > cols - 4 and line1:
        print(MARK + SEP.join(line1) + "\n" + MARK + SEP.join(line2))
    else:
        print(one_line)

if __name__ == "__main__":
    main()
