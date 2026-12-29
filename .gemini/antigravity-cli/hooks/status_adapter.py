"""Translate Antigravity CLI statusLine JSON for the shared status line renderer."""
from datetime import datetime, timezone
import json
import os
import sys
import time
from pathlib import Path

_HOOKS_DIR = str(Path(__file__).resolve().parent)
if _HOOKS_DIR not in sys.path:
    sys.path.insert(0, _HOOKS_DIR)

from statusline import is_herdr_mode, is_num, render, write_json_atomic  # noqa: E402

_GEMINI_BUCKETS = ("gemini-5h", "gemini-weekly")
_DONE_SUBAGENT_STATES = frozenset({
    "done", "completed", "finished", "failed", "error",
    "cancelled", "canceled", "stopped", "idle", "killed",
})
_CYCLE_MODE_LABELS = {
    "plan": ("plan", "info"),
    "auto": ("auto", "warn"),
    "accept-edits": ("edits", "info"),
}


def _parse_ts(value) -> float:
    if isinstance(value, str) and value:
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return 0.0
    if is_num(value):
        return value / 1000.0 if value > 1e12 else float(value)
    return 0.0


def _parse_resets_at(quota: dict, now: float | None = None) -> float | None:
    end = _parse_ts(quota.get("reset_time"))
    if end > 0.0:
        return end
    reset_in = quota.get("reset_in_seconds")
    if is_num(reset_in):
        return (time.time() if now is None else now) + float(reset_in)
    return None


def _normalize_bucket(bucket: dict, now: float) -> tuple[dict | None, float]:
    if not isinstance(bucket, dict):
        return None, 0.0
    rem = bucket.get("remaining_fraction")
    if not is_num(rem) or not (0.0 <= rem <= 1.0):
        return None, 0.0
    end = _parse_resets_at(bucket, now=now)
    if end is None or end <= now:
        return None, 0.0
    reset_time = bucket.get("reset_time")
    if not isinstance(reset_time, str) or not reset_time:
        reset_time = datetime.fromtimestamp(end, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "remaining_fraction": float(rem),
        "reset_time": reset_time,
        "observed": now,
    }, end


def herdr_usage(quotas: dict, *, force: bool = False) -> None:
    """Persist Gemini quota windows atomically for Herdr's status panel."""
    if not isinstance(quotas, dict) or not quotas:
        return
    now = time.time()
    incoming: dict[str, tuple[dict, float]] = {}
    for name in _GEMINI_BUCKETS:
        entry, end = _normalize_bucket(quotas.get(name), now)
        if entry is not None:
            incoming[name] = (entry, end)
    if not incoming:
        return

    folder = Path.home() / ".cache/herdr-app"
    if not force and not folder.is_dir():
        return
    try:
        import fcntl

        folder.mkdir(parents=True, mode=0o700, exist_ok=True)
        path = folder / "gemini-usage.json"
        with (folder / ".gemini-usage.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                prev = json.loads(path.read_text())
                if not isinstance(prev, dict):
                    prev = {}
            except (ValueError, OSError):
                prev = {}
            out = {}
            changed = False
            for name in _GEMINI_BUCKETS:
                old = prev.get(name) if isinstance(prev.get(name), dict) else {}
                old_end = _parse_ts(old.get("reset_time"))
                old_rem = old.get("remaining_fraction")
                old_obs = float(old.get("observed") or 0.0) if is_num(old.get("observed")) else 0.0
                if old_end > now and is_num(old_rem):
                    out[name] = old

                pair = incoming.get(name)
                if pair is None:
                    continue
                entry, end = pair
                if name in out:
                    if end < old_end - 120:
                        continue
                    if abs(end - old_end) <= 120:
                        # Avoid regressing to a higher remaining fraction from an idle session.
                        if entry["remaining_fraction"] > old_rem:
                            continue
                        # Refresh observed timestamp at most every 60s when unchanged.
                        if entry["remaining_fraction"] == old_rem and now - old_obs < 60:
                            continue
                out[name] = entry
                changed = True
            if changed:
                write_json_atomic(path, out, dir_mode=0o700)
    except Exception:
        pass


def _pick_weekly_quota(state: dict) -> dict:
    """Pick the active model's weekly quota bucket, preferring native model.quota_bucket."""
    quotas = state.get("quota") or {}
    if not isinstance(quotas, dict) or not quotas:
        return {}
    model = state.get("model") or {}
    candidates: list[str] = []

    raw_bucket = model.get("quota_bucket")
    if isinstance(raw_bucket, str) and raw_bucket:
        if raw_bucket.endswith("-5h"):
            candidates.append(raw_bucket[:-3] + "-weekly")
        candidates.append(raw_bucket)

    label = (model.get("id") or model.get("display_name") or "").lower()
    fallback = (
        ("3p-weekly", "gemini-weekly")
        if ("claude" in label or "gpt" in label)
        else ("gemini-weekly", "3p-weekly")
    )
    candidates.extend(fallback)
    candidates.extend(k for k in quotas if isinstance(k, str) and k.endswith("-weekly"))

    seen: set[str] = set()
    for key in candidates:
        if key in seen:
            continue
        seen.add(key)
        bucket = quotas.get(key)
        if isinstance(bucket, dict) and bucket.get("remaining_fraction") is not None:
            return bucket
    return {}


def _adapt_context_window(ctx: dict) -> dict:
    """Preserve agy's compaction-aligned used_percentage; never leak cumulative total_input_tokens."""
    if not isinstance(ctx, dict):
        return {}
    cur = ctx.get("current_usage")
    has_cur = isinstance(cur, dict) and bool(cur)
    live_tokens: int | None = None
    if has_cur:
        total = (
            (cur.get("input_tokens") or 0)
            + (cur.get("cache_creation_input_tokens") or 0)
            + (cur.get("cache_read_input_tokens") or 0)
        )
        if total > 0:
            live_tokens = int(total)

    used_pct = ctx.get("used_percentage")
    # Trust agy's native used_percentage (aligned with active auto-compaction ceiling since 1.5.30).
    if used_pct is None and live_tokens is not None:
        ctx_size = ctx.get("context_window_size")
        if is_num(ctx_size) and ctx_size > 0:
            used_pct = min(100.0, live_tokens / ctx_size * 100.0)

    return {
        "used_percentage": used_pct,
        "has_current_usage": has_cur,
        "live_tokens": live_tokens,
    }


def _extract_badges(state: dict) -> list[dict]:
    """Build compact contextual operational badges hidden by custom statusLine."""
    badges: list[dict] = []

    cycle_mode = state.get("cycle_mode")
    if isinstance(cycle_mode, str) and cycle_mode.strip():
        key = cycle_mode.strip().lower()
        text, tone = _CYCLE_MODE_LABELS.get(key, (key, "info"))
        badges.append({"text": text, "tone": tone})

    if state.get("tool_confirmation_pending") is True:
        badges.append({"text": "approve", "tone": "danger"})

    subagents = state.get("subagents")
    if isinstance(subagents, list) and subagents:
        active = sum(
            1 for s in subagents
            if isinstance(s, dict) and str(s.get("status") or "").strip().lower() not in _DONE_SUBAGENT_STATES
        )
        if active > 0:
            badges.append({"text": f"{active} sub", "tone": "info"})

    return badges


def adapt(state: dict, *, in_herdr: bool | None = None) -> tuple[dict, int]:
    """Convert raw Antigravity StatusLineData into renderer payload and column count."""
    if in_herdr is None:
        in_herdr = is_herdr_mode()

    model = state.get("model") or {}
    ws = state.get("workspace") or {}
    current_dir = ws.get("current_dir") or state.get("cwd") or ""
    project_dir = ws.get("project_dir") or current_dir

    weekly: dict = {}
    if not in_herdr:
        quota = _pick_weekly_quota(state)
        rem = quota.get("remaining_fraction")
        if is_num(rem):
            weekly["used_percentage"] = max(0.0, min(100.0, 100.0 * (1.0 - float(rem))))
            resets_at = _parse_resets_at(quota)
            if resets_at is not None:
                weekly["resets_at"] = resets_at

    adapted = {
        "workspace": {"project_dir": project_dir, "current_dir": current_dir},
        "model": {
            "id": model.get("id"),
            "display_name": model.get("display_name") or model.get("id") or "Antigravity",
        },
        "effort": {"level": model.get("effort")},
        "context_window": _adapt_context_window(state.get("context_window") or {}),
        "rate_limits": {"seven_day": weekly} if weekly else {},
        "cost": {"total_cost_usd": (state.get("cost") or {}).get("total_usd")},
        "badges": _extract_badges(state),
    }
    raw_cols = state.get("terminal_width") or os.environ.get("COLUMNS") or 0
    try:
        cols = max(0, int(raw_cols))
    except (TypeError, ValueError):
        cols = 0
    return adapted, cols


def main():
    try:
        state = json.load(sys.stdin)
        if not isinstance(state, dict):
            raise ValueError("expected JSON object")
    except Exception:
        print("⚠ parse error")
        return

    if os.getenv("DEBUG_STATUSLINE"):
        import tempfile

        snap = {k: v for k, v in state.items() if k != "email"}
        debug_path = Path(tempfile.gettempdir()) / "antigravity-statusline-raw.json"
        debug_path.write_text(json.dumps(snap, indent=2, default=str))

    in_herdr = is_herdr_mode()
    herdr_usage(state.get("quota") or {}, force=in_herdr)
    adapted, cols = adapt(state, in_herdr=in_herdr)
    print(render(adapted, cols=cols, in_herdr=in_herdr))


if __name__ == "__main__":
    main()
