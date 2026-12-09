"""Render Antigravity session data in the shared status line."""
from datetime import datetime
import json
import os
import runpy
import sys
import tempfile
import time
from io import StringIO
from pathlib import Path


def _pick_weekly_quota(state: dict) -> dict:
    quotas = state.get("quota") or {}
    model = state.get("model") or {}
    label = (model.get("id") or model.get("display_name") or "").lower()
    order = (
        ("3p-weekly", "gemini-weekly")
        if ("claude" in label or "gpt" in label)
        else ("gemini-weekly", "3p-weekly")
    )
    for key in order:
        bucket = quotas.get(key)
        if isinstance(bucket, dict) and bucket.get("remaining_fraction") is not None:
            return bucket
    return {}


def _parse_resets_at(quota: dict) -> float | None:
    reset_time = quota.get("reset_time")
    if isinstance(reset_time, str) and reset_time:
        try:
            return datetime.fromisoformat(reset_time.replace("Z", "+00:00")).timestamp()
        except ValueError:
            pass
    reset_in = quota.get("reset_in_seconds")
    if reset_in is not None:
        return time.time() + float(reset_in)
    return None


def _adapt_context_window(ctx: dict) -> dict:
    out = dict(ctx)
    cur = ctx.get("current_usage") or {}
    if isinstance(cur, dict) and cur:
        live_tokens = (
            (cur.get("input_tokens") or 0)
            + (cur.get("cache_creation_input_tokens") or 0)
            + (cur.get("cache_read_input_tokens") or 0)
        )
        if live_tokens > 0:
            out["total_input_tokens"] = live_tokens
            ctx_size = ctx.get("context_window_size") or 0
            if ctx_size > 0:
                out["used_percentage"] = min(100.0, live_tokens / ctx_size * 100.0)
    return out


def main():
    state = json.load(sys.stdin)
    if os.getenv("DEBUG_STATUSLINE"):
        snap = {k: v for k, v in state.items() if k != "email"}
        debug_path = Path(tempfile.gettempdir()) / "antigravity-statusline-raw.json"
        debug_path.write_text(json.dumps(snap, indent=2, default=str))

    model = state.get("model") or {}
    quota = _pick_weekly_quota(state)
    weekly = {}
    if quota.get("remaining_fraction") is not None:
        weekly["used_percentage"] = max(
            0.0, min(100.0, 100.0 * (1.0 - float(quota["remaining_fraction"])))
        )
        resets_at = _parse_resets_at(quota)
        if resets_at is not None:
            weekly["resets_at"] = resets_at

    ws = state.get("workspace") or {}
    project_dir = ws.get("project_dir") or ws.get("current_dir") or state.get("cwd") or ""

    adapted = {
        "workspace": {"project_dir": project_dir},
        "model": {"display_name": model.get("display_name") or model.get("id") or "Antigravity"},
        "effort": {"level": model.get("effort")},
        "context_window": _adapt_context_window(state.get("context_window") or {}),
        "rate_limits": {"seven_day": weekly},
        "cost": {"total_cost_usd": (state.get("cost") or {}).get("total_usd")},
    }
    os.environ["COLUMNS"] = str(state.get("terminal_width") or 0)

    sys.stdin = StringIO(json.dumps(adapted))
    runpy.run_path(str(Path(__file__).with_name("statusline.py")), run_name="__main__")


if __name__ == "__main__":
    main()
