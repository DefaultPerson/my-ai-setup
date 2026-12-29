#!/usr/bin/env python3
"""Claude Code status line: [dir > branch >] model > effort > [badges] > [rate limits] > context > [cold] > [cost]"""
import json
import os
import re
import sys
import time
from pathlib import Path

# Force UTF-8 stdout so the accent rail (▌), arrow separator (›) and ⚠ marker
# don't crash print() on consoles whose default encoding isn't UTF-8.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

# Traffic-light colors — Claude-branded (warm earth)
GREEN = "\033[38;2;110;176;90m"    # leaf  #6eb05a
YELLOW = "\033[38;2;224;164;88m"   # amber #e0a458
RED = "\033[38;2;192;57;43m"       # brick #c0392b

ANSI_RE = re.compile(r"\x1b(?:\[[0-9;]*m|\][^\x07\x1b]*(?:\x07|\x1b\\))")
_CTX_SUFFIX_RE = re.compile(r"\s*(?:\([^)]*\bcontext\b[^)]*\)|\[[0-9]+[kKmM]\])\s*$", re.IGNORECASE)
_EFFORT_WORD_RE = re.compile(r"\s*\((?:low|medium|high|xhigh|extra|max|minimal)\)\s*$", re.IGNORECASE)
_GIT_CACHE_TTL = 2.0


def is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def write_json_atomic(path: Path, payload: dict, *, dir_mode: int | None = None) -> None:
    """Atomically write JSON to path (0o600 via NamedTemporaryFile); cleans up temp file on error."""
    import tempfile

    tmp_name = None
    try:
        if dir_mode is None:
            path.parent.mkdir(parents=True, exist_ok=True)
        else:
            path.parent.mkdir(parents=True, mode=dir_mode, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as tmp:
            tmp_name = tmp.name
            json.dump(payload, tmp)
        os.replace(tmp_name, path)
        tmp_name = None
    finally:
        if tmp_name:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass


def _git_cache_path() -> Path:
    return Path.home() / ".cache/statusline-git.json"


def _parse_cols(raw) -> int:
    try:
        return max(0, int(raw or 0))
    except (TypeError, ValueError):
        return 0


def visible_len(s: str) -> int:
    """Length of string ignoring ANSI color and OSC-8 hyperlink escapes."""
    return len(ANSI_RE.sub("", s))


def _is_within(child: str, parent: str) -> bool:
    if not child or not parent:
        return False
    if child == parent:
        return True
    try:
        return Path(child).resolve().is_relative_to(Path(parent).resolve())
    except Exception:
        return False


def clean_model_name(model: str, effort: str | None) -> str:
    """Strip context-window and matching effort suffixes without breaking variant names."""
    out = _CTX_SUFFIX_RE.sub("", model or "").strip()
    if effort:
        exact = re.compile(rf"\s*\({re.escape(effort)}\)\s*$", re.IGNORECASE)
        cleaned = exact.sub("", out).strip()
        if cleaned == out:
            cleaned = _EFFORT_WORD_RE.sub("", out).strip()
        out = cleaned
    return out or model or "?"


def get_repo(cwd: str) -> tuple[str, str]:
    """Root and branch (or @short-sha on detached HEAD) of the git checkout containing cwd."""
    if not cwd:
        return "", ""
    now = time.time()
    cache_path = _git_cache_path()
    cache = {}
    try:
        raw = json.loads(cache_path.read_text())
        if isinstance(raw, dict):
            cache = raw
            entry = cache.get(cwd)
            if isinstance(entry, dict) and now - float(entry.get("ts") or 0) < _GIT_CACHE_TTL:
                return str(entry.get("root") or ""), str(entry.get("branch") or "")
    except Exception:
        pass

    import subprocess

    root, branch = "", ""
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
    try:
        result = subprocess.run(
            ["git", "-C", cwd, "rev-parse", "--show-toplevel", "--abbrev-ref", "HEAD"],
            capture_output=True, text=True, timeout=0.4, check=True, env=env,
        )
        lines = result.stdout.splitlines()
        if len(lines) >= 2:
            root, branch = lines[0], lines[1]
        if branch == "HEAD":
            sha = subprocess.run(
                ["git", "-C", cwd, "rev-parse", "--short", "HEAD"],
                capture_output=True, text=True, timeout=0.4, check=True, env=env,
            ).stdout.strip()
            if sha:
                branch = f"@{sha}"
    except Exception:
        pass

    try:
        cache = {
            k: v for k, v in cache.items()
            if isinstance(v, dict) and now - float(v.get("ts") or 0) < 30.0
        }
        if len(cache) >= 16:
            oldest = min(cache, key=lambda k: float(cache[k].get("ts") or 0))
            cache.pop(oldest, None)
        cache[cwd] = {"root": root, "branch": branch, "ts": now}
        write_json_atomic(cache_path, cache)
    except Exception:
        pass
    return root, branch


def format_bar(pct: float, width: int = 7) -> tuple[str, str]:
    """Build colored progress bar: [####---]"""
    pct = max(0.0, min(100.0, float(pct)))
    filled = round(pct / 100 * width)
    if pct > 0 and filled == 0:
        filled = 1
    filled = max(0, min(filled, width))

    color = GREEN if pct < 50 else (YELLOW if pct < 80 else RED)
    D = "\033[2m"   # dim
    R = "\033[0m"   # reset
    return f"{color}[{'#' * filled}{D}{'-' * (width - filled)}{R}{color}]{R}", color


def fmt_tokens(tokens: float) -> str:
    """Format live token count compactly without ever emitting '0k' for non-zero counts."""
    if tokens >= 1000:
        return f"{tokens / 1000:.0f}k"
    return f"{int(round(tokens))}"


def fmt_left(resets_at: float, now: float | None = None) -> str:
    """Time left until a rate-limit window resets: '6d23h', '1h59m', '40m', or '<1m'."""
    left = max(0, round(resets_at - (time.time() if now is None else now)))
    if left < 60:
        return "<1m"
    if left >= 86400:
        days, rem = divmod(left, 86400)
        hours = rem // 3600
        return f"{days}d{hours}h" if hours else f"{days}d"
    if left >= 3600:
        hours, rem = divmod(left, 3600)
        mins = rem // 60
        return f"{hours}h{mins}m" if mins else f"{hours}h"
    return f"{left // 60}m"


def is_herdr_mode() -> bool:
    mode = (os.environ.get("STATUSLINE_MODE") or "").strip().lower()
    if mode == "herdr":
        return True
    if mode == "standalone":
        return False
    return bool(os.environ.get("HC_TERMINAL_ID"))


def herdr_usage(limits: dict, *, force: bool = False) -> None:
    """Persist Claude quota windows atomically for Herdr's status panel."""
    if not isinstance(limits, dict) or not limits:
        return
    now = int(time.time())
    incoming: dict[str, tuple[float, float]] = {}
    for name in ("five_hour", "seven_day"):
        window = limits.get(name)
        if not isinstance(window, dict):
            continue
        pct, end = window.get("used_percentage"), window.get("resets_at")
        if is_num(pct) and is_num(end) and 0 <= pct <= 100 and end > now:
            incoming[name] = (pct, end)
    if not incoming:
        return

    folder = Path.home() / ".cache/herdr-app"
    if not force and not folder.is_dir():
        return
    try:
        import fcntl

        folder.mkdir(parents=True, mode=0o700, exist_ok=True)
        path = folder / "claude-usage.json"
        with (folder / ".usage.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                prev = json.loads(path.read_text())
                if not isinstance(prev, dict):
                    prev = {}
            except (ValueError, OSError):
                prev = {}
            out = {}
            for name in ("five_hour", "seven_day"):
                old = prev.get(name) if isinstance(prev.get(name), dict) else {}
                old_end, old_util = old.get("resets_at"), old.get("utilization")
                old_valid = is_num(old_end) and old_end > now and is_num(old_util)
                if old_valid:
                    out[name] = old

                pair = incoming.get(name)
                if pair is None:
                    continue
                pct, end = pair
                # Idle sessions can repeat earlier readings after a newer turn.
                if old_valid:
                    if end < old_end - 120:
                        continue
                    if abs(end - old_end) <= 120 and pct <= old_util:
                        continue
                out[name] = {"observed": now, "utilization": pct, "resets_at": end}
            if out != prev:
                write_json_atomic(path, out, dir_mode=0o700)
    except Exception:
        pass


def _live_context(ctx_window: dict) -> tuple[float | None, float | None]:
    """Return (used_percentage, live_tokens) or (None, None) when no live turn exists yet."""
    pct = ctx_window.get("used_percentage")
    if not is_num(pct):
        return None, None

    cur = ctx_window.get("current_usage")
    has_cur = isinstance(cur, dict) and bool(cur)
    tokens: float | None = None
    if has_cur:
        live = (
            (cur.get("input_tokens") or 0)
            + (cur.get("cache_creation_input_tokens") or 0)
            + (cur.get("cache_read_input_tokens") or 0)
        )
        if live > 0:
            tokens = float(live)
    if tokens is None:
        raw_tok = ctx_window.get("total_input_tokens")
        if is_num(raw_tok) and raw_tok > 0:
            tokens = float(raw_tok)

    # Resumed/empty sessions before the first API response report pct=0, tokens=0, current_usage=null.
    if pct <= 0 and tokens is None and not has_cur:
        return None, None
    return float(pct), tokens


def render(data: dict, cols: int | None = None, *, in_herdr: bool | None = None) -> str:
    """Render Claude Code status line from JSON payload."""
    if in_herdr is None:
        in_herdr = is_herdr_mode()

    workspace = data.get("workspace") or {}
    current_dir = workspace.get("current_dir") or data.get("cwd") or ""
    project_dir = workspace.get("project_dir") or current_dir
    model_obj = data.get("model") or {}
    model_raw = model_obj.get("display_name") or model_obj.get("id") or "?"
    effort = (data.get("effort") or {}).get("level")
    worktree = data.get("worktree") or {}
    wt_name = worktree.get("name") or workspace.get("git_worktree") or ""
    wt_path = worktree.get("path") or ""
    wt_branch = worktree.get("branch") or ""

    # Reuse worktree branch without spawning git when current_dir is inside the worktree.
    if wt_path and wt_branch and (not current_dir or _is_within(current_dir, wt_path)):
        root, branch = wt_path, wt_branch
    else:
        root, branch = get_repo(current_dir or project_dir)

    moved = bool(root and (not project_dir or not _is_within(project_dir, root)))
    folder_target = root if moved else (project_dir or current_dir)
    folder = Path(folder_target).name if folder_target else ""

    ctx_window = data.get("context_window") or {}
    pct, tokens = _live_context(ctx_window)

    seven_day = (data.get("rate_limits") or {}).get("seven_day")
    if not isinstance(seven_day, dict):
        seven_day = {}

    cache = data.get("prompt_cache") or {}
    recache = cache.get("recache_tokens_if_cold")
    show_cold = (
        cache.get("caching_observed") is True
        and cache.get("warm") is False
        and is_num(recache)
        and recache > 100_000
    )

    cost_usd = (data.get("cost") or {}).get("total_cost_usd")
    if not is_num(cost_usd) or cost_usd <= 0:
        cost_usd = None

    fast_mode = data.get("fast_mode") is True
    agent_name = (data.get("agent") or {}).get("name") or ""

    # ANSI colors — Claude-branded palette (warm earth)
    D = "\033[2m"   # dim
    R = "\033[0m"   # reset
    SEP = f" {D}›{R} "
    FOLDER = "\033[38;2;235;219;188m"  # manilla cream
    BRANCH = "\033[38;2;212;162;127m"  # kraft tan
    CL = "\033[38;2;217;119;87m"       # claude coral (model)
    EFFORT = "\033[38;2;156;142;126m"  # warm taupe
    MONEY = "\033[38;2;201;169;79m"    # muted gold

    # Inside Herdr, the pane header already shows project_dir & branch,
    # so only show dir > branch when the session moved into another repo/worktree.
    line1 = []
    if (not in_herdr) or moved:
        if folder:
            line1.append(f"{FOLDER}{folder}{R}")
        if branch:
            line1.append(f"{BRANCH}{branch}{R}")

    model = clean_model_name(model_raw, effort)

    def build_line2(*, show_tokens: bool = True, bar_width: int = 7, show_cost: bool = True) -> list[str]:
        parts = [f"{CL}{model}{R}"]
        if effort:
            parts.append(f"{EFFORT}{effort}{R}")
        if fast_mode:
            parts.append(f"{YELLOW}fast{R}")
        if wt_name and wt_name != folder:
            parts.append(f"{BRANCH}wt:{wt_name}{R}")
        if agent_name:
            parts.append(f"{EFFORT}@{agent_name}{R}")

        # Weekly quota with reset countdown (standalone only; Herdr renders live quotas in its bar).
        if not in_herdr:
            rl_pct = seven_day.get("used_percentage")
            if is_num(rl_pct):
                rl_val = float(rl_pct)
                rl_color = GREEN if rl_val < 50 else (YELLOW if rl_val < 80 else RED)
                resets_at = seven_day.get("resets_at")
                countdown = f" {D}({fmt_left(resets_at)}){R}" if is_num(resets_at) else ""
                parts.append(f"{rl_color}{rl_val:.0f}%{R}{countdown}")

        if pct is not None:
            bar, color = format_bar(pct, width=bar_width)
            seg = f"{bar} {color}{pct:.0f}%{R}"
            if show_tokens and tokens is not None:
                seg += f" {D}{fmt_tokens(tokens)}{R}"
            parts.append(seg)

        if show_cold:
            parts.append(f"{YELLOW}cold {recache / 1000:.0f}k{R}")

        if show_cost and cost_usd is not None:
            parts.append(f"{MONEY}${cost_usd:.2f}{R}")
        return parts

    # Accent marker (coral) on each line; keep ▌ as leading glyph for Herdr snippet chrome filter.
    MARK = f"{CL}▌{R} "
    width = _parse_cols(os.environ.get("COLUMNS") if cols is None else cols)
    limit = width - 4 if width else 0

    line2_full = build_line2()
    one_line = MARK + SEP.join(line1 + line2_full)
    if not limit or visible_len(one_line) <= limit:
        return one_line

    # Progressive compaction so narrow splits never clip the context % or cold warning.
    line2 = line2_full
    for opts in (
        {"show_tokens": False, "bar_width": 7, "show_cost": True},
        {"show_tokens": False, "bar_width": 5, "show_cost": True},
        {"show_tokens": False, "bar_width": 5, "show_cost": False},
    ):
        if visible_len(MARK + SEP.join(line2)) <= limit:
            break
        line2 = build_line2(**opts)

    if line1:
        return MARK + SEP.join(line1) + "\n" + MARK + SEP.join(line2)
    return MARK + SEP.join(line2)


def main():
    try:
        raw = sys.stdin.read()
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("expected JSON object")
    except Exception:
        print("⚠ parse error")
        return

    if os.getenv("DEBUG_STATUSLINE"):
        import tempfile

        debug_path = Path(tempfile.gettempdir()) / "claude-statusline-debug.json"
        debug_path.write_text(json.dumps(data, indent=2, default=str))

    in_herdr = is_herdr_mode()
    herdr_usage(data.get("rate_limits") or {}, force=in_herdr)
    print(render(data, in_herdr=in_herdr))


if __name__ == "__main__":
    main()
