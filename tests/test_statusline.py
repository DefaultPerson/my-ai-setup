"""Unit tests for Claude Code and Antigravity CLI status lines."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


claude_sl = _load_module("claude_statusline", REPO / ".claude/hooks/statusline.py")
agy_sl = _load_module("statusline", REPO / ".gemini/antigravity-cli/hooks/statusline.py")
agy_adapter = _load_module("agy_status_adapter", REPO / ".gemini/antigravity-cli/hooks/status_adapter.py")


def _plain(s: str) -> str:
    return claude_sl.ANSI_RE.sub("", s)


class ModelCleaningTests(unittest.TestCase):
    def test_preserves_variants_and_strips_effort_and_context(self):
        cases = [
            ("Opus 5.6 (1M context)", "xhigh", "Opus 5.6"),
            ("Opus 5.6 [1m]", "high", "Opus 5.6"),
            ("Claude Sonnet 5.6 (200k context)", None, "Claude Sonnet 5.6"),
            ("Gemini Neon (XHigh)", "xhigh", "Gemini Neon"),
            ("Gemini Neon (Extra)", "xhigh", "Gemini Neon"),
            ("Gemini Neon (XHigh)", None, "Gemini Neon (XHigh)"),
            ("Orchestrator (Neon)", "high", "Orchestrator (Neon)"),
            ("Orchestrator (Neon)", None, "Orchestrator (Neon)"),
            ("Future Model 9 (Ultra)", "ultra", "Future Model 9"),
            ("Future Model 9 (Fast)", "high", "Future Model 9 (Fast)"),
        ]
        for mod in (claude_sl, agy_sl):
            for raw, effort, expected in cases:
                self.assertEqual(mod.clean_model_name(raw, effort), expected, (mod.__name__, raw, effort))


class FormatHelpersTests(unittest.TestCase):
    def test_fmt_left_precision(self):
        now = 1_700_000_000.0
        for mod in (claude_sl, agy_sl):
            self.assertEqual(mod.fmt_left(now + 30, now=now), "<1m")
            self.assertEqual(mod.fmt_left(now + 2400, now=now), "40m")
            self.assertEqual(mod.fmt_left(now + 7190, now=now), "1h59m")
            self.assertEqual(mod.fmt_left(now + 7200, now=now), "2h")
            self.assertEqual(mod.fmt_left(now + 86400 * 6 + 3600 * 23, now=now), "6d23h")
            self.assertEqual(mod.fmt_left(now + 86400 * 2, now=now), "2d")

    def test_fmt_tokens_never_prints_0k(self):
        for mod in (claude_sl, agy_sl):
            self.assertEqual(mod.fmt_tokens(650), "650")
            self.assertEqual(mod.fmt_tokens(1500), "2k")
            self.assertEqual(mod.fmt_tokens(328000), "328k")

    def test_visible_len_ignores_osc8(self):
        s = "\033[38;2;217;119;87m\033]8;;https://example.com\007#123\033]8;;\007\033[0m"
        self.assertEqual(claude_sl.visible_len(s), 4)
        self.assertEqual(agy_sl.visible_len(s), 4)

    def test_non_numeric_columns_and_malformed_rate_limits(self):
        payload = {
            "workspace": {"project_dir": "/tmp/app", "current_dir": "/tmp/app"},
            "model": {"display_name": "Opus 5.6"},
            "rate_limits": {"seven_day": {"used_percentage": True, "resets_at": "bad"}},
        }
        for mod in (claude_sl, agy_sl):
            with mock.patch.dict(os.environ, {"COLUMNS": "not-a-number"}), mock.patch.object(
                mod, "get_repo", return_value=("/tmp/app", "main")
            ):
                out = _plain(mod.render(payload, in_herdr=False))
                self.assertIn("Opus 5.6", out)
                self.assertNotIn("› ›", out)


class ClaudeStatuslineTests(unittest.TestCase):
    def test_handles_null_fields_without_crashing(self):
        payload = {
            "workspace": None,
            "model": None,
            "effort": None,
            "context_window": None,
            "rate_limits": None,
            "prompt_cache": None,
            "cost": None,
            "worktree": None,
            "agent": None,
        }
        out = _plain(claude_sl.render(payload, cols=120, in_herdr=True))
        self.assertEqual(out, "▌ ?")

    def test_cold_cache_requires_caching_observed(self):
        base = {
            "workspace": {"project_dir": "/tmp", "current_dir": "/tmp"},
            "model": {"display_name": "Opus 5.6"},
            "prompt_cache": {"warm": False, "caching_observed": False, "recache_tokens_if_cold": 150_000},
        }
        with mock.patch.object(claude_sl, "get_repo", return_value=("", "")):
            self.assertNotIn("cold", _plain(claude_sl.render(base, cols=120, in_herdr=True)))
            base["prompt_cache"]["caching_observed"] = True
            self.assertIn("cold 150k", _plain(claude_sl.render(base, cols=120, in_herdr=True)))

    def test_resumed_empty_context_omits_0k_bar(self):
        payload = {
            "workspace": {"project_dir": "/tmp/app", "current_dir": "/tmp/app"},
            "model": {"display_name": "Opus 5.6"},
            "effort": {"level": "xhigh"},
            "context_window": {"used_percentage": 0, "total_input_tokens": 0, "current_usage": None},
            "cost": {"total_cost_usd": 52.39},
        }
        with mock.patch.object(claude_sl, "get_repo", return_value=("/tmp/app", "main")):
            out = _plain(claude_sl.render(payload, cols=120, in_herdr=True))
        self.assertNotIn("0k", out)
        self.assertNotIn("[-------]", out)
        self.assertIn("$52.39", out)

    def test_herdr_vs_standalone_mode_and_moved_worktree(self):
        now = time.time()
        payload = {
            "workspace": {"project_dir": "/tmp/app", "current_dir": "/tmp/app"},
            "model": {"display_name": "Opus 5.6 (1M context)"},
            "effort": {"level": "xhigh"},
            "fast_mode": True,
            "agent": {"name": "reviewer"},
            "context_window": {"used_percentage": 43, "total_input_tokens": 328_000},
            "rate_limits": {"seven_day": {"used_percentage": 35, "resets_at": now + 90000}},
            "cost": {"total_cost_usd": 9.61},
        }
        with mock.patch.object(claude_sl, "get_repo", return_value=("/tmp/app", "main")):
            standalone = _plain(claude_sl.render(payload, cols=140, in_herdr=False))
            herdr = _plain(claude_sl.render(payload, cols=140, in_herdr=True))
        self.assertIn("app › main › Opus 5.6 › xhigh › fast › @reviewer › 35%", standalone)
        self.assertIn("[###----] 43% 328k", standalone)
        self.assertNotIn("app › main", herdr)
        self.assertNotIn("35%", herdr)
        self.assertIn("Opus 5.6 › xhigh › fast › @reviewer › [###----] 43% 328k › $9.61", herdr)

        with mock.patch.object(claude_sl, "get_repo", return_value=("/tmp/other-wt", "feat/x")):
            moved = _plain(claude_sl.render(payload, cols=140, in_herdr=True))
        self.assertIn("other-wt › feat/x › Opus 5.6", moved)

    def test_worktree_fast_path_and_badge(self):
        payload = {
            "workspace": {"project_dir": "/tmp/app", "current_dir": "/tmp/wt/dir"},
            "worktree": {"name": "fix-auth", "path": "/tmp/wt/dir", "branch": "feat/auth"},
            "model": {"display_name": "Opus 5.6"},
        }
        with mock.patch.object(claude_sl, "get_repo", side_effect=AssertionError("should not spawn git")):
            out = _plain(claude_sl.render(payload, cols=140, in_herdr=True))
        self.assertIn("dir › feat/auth › Opus 5.6 › wt:fix-auth", out)

    def test_narrow_terminal_splits_and_compacts(self):
        payload = {
            "workspace": {"project_dir": "/tmp/app", "current_dir": "/tmp/app"},
            "model": {"display_name": "Opus 5.6"},
            "effort": {"level": "xhigh"},
            "context_window": {"used_percentage": 78, "total_input_tokens": 620_000},
            "cost": {"total_cost_usd": 123.45},
        }
        with mock.patch.object(claude_sl, "get_repo", return_value=("/tmp/app", "main")):
            narrow_herdr = _plain(claude_sl.render(payload, cols=44, in_herdr=True))
            wrapped_standalone = _plain(claude_sl.render(payload, cols=56, in_herdr=False))
        self.assertIn("78%", narrow_herdr)
        self.assertNotIn("$123.45", narrow_herdr)
        self.assertLessEqual(len(narrow_herdr), 40)
        self.assertIn("\n▌ ", wrapped_standalone)
        self.assertTrue(wrapped_standalone.startswith("▌ app › main\n▌ Opus 5.6"))

    def test_herdr_usage_atomic_and_monotonic(self):
        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td)
            now = time.time()
            with mock.patch.object(Path, "home", return_value=fake_home):
                claude_sl.herdr_usage(
                    {"five_hour": {"used_percentage": 40, "resets_at": now + 3600}},
                    force=True,
                )
                claude_sl.herdr_usage(
                    {"five_hour": {"used_percentage": 20, "resets_at": now + 3590}},
                    force=True,
                )
                saved = json.loads((fake_home / ".cache/herdr-app/claude-usage.json").read_text())
                self.assertEqual(saved["five_hour"]["utilization"], 40)
                claude_sl.herdr_usage(
                    {"five_hour": {"used_percentage": 55, "resets_at": now + 3600}},
                    force=True,
                )
                saved = json.loads((fake_home / ".cache/herdr-app/claude-usage.json").read_text())
                self.assertEqual(saved["five_hour"]["utilization"], 55)


class AntigravityAdapterTests(unittest.TestCase):
    def test_preserves_compaction_pct_and_blocks_cumulative_leak(self):
        ctx_active = agy_adapter._adapt_context_window({
            "total_input_tokens": 900_000,
            "context_window_size": 1_048_576,
            "used_percentage": 76.0,
            "current_usage": {"input_tokens": 100_000, "cache_creation_input_tokens": 16_000, "cache_read_input_tokens": 300_000},
        })
        self.assertEqual(ctx_active["used_percentage"], 76.0)
        self.assertEqual(ctx_active["live_tokens"], 416_000)

        ctx_fallback = agy_adapter._adapt_context_window({
            "context_window_size": 1_000_000,
            "used_percentage": None,
            "current_usage": {"input_tokens": 250_000, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0},
        })
        self.assertAlmostEqual(ctx_fallback["used_percentage"], 25.0)

        ctx_post_compact = agy_adapter._adapt_context_window({
            "total_input_tokens": 900_000,
            "context_window_size": 1_048_576,
            "used_percentage": 12.0,
            "current_usage": None,
        })
        self.assertIsNone(ctx_post_compact["live_tokens"])
        out = _plain(agy_sl.render({
            "workspace": {"project_dir": "/tmp/app", "current_dir": "/tmp/app"},
            "model": {"display_name": "Gemini Neon (XHigh)"},
            "effort": {"level": "xhigh"},
            "context_window": ctx_post_compact,
        }, cols=120, in_herdr=True))
        self.assertIn("[#------] 12%", out)
        self.assertNotIn("900k", out)

    def test_parse_ts_formats(self):
        self.assertGreater(agy_adapter._parse_ts("2027-01-01T00:00:00Z"), 1_700_000_000)
        self.assertAlmostEqual(agy_adapter._parse_ts(1_700_000_000_000), 1_700_000_000.0)
        self.assertEqual(agy_adapter._parse_ts("invalid"), 0.0)

    def test_quota_bucket_prefers_native_field(self):
        state = {
            "model": {"id": "future-model-x", "display_name": "Future X", "quota_bucket": "partner-5h"},
            "quota": {
                "gemini-weekly": {"remaining_fraction": 0.9},
                "partner-weekly": {"remaining_fraction": 0.4},
                "partner-5h": {"remaining_fraction": 0.5},
            },
        }
        picked = agy_adapter._pick_weekly_quota(state)
        self.assertEqual(picked["remaining_fraction"], 0.4)

    def test_standalone_and_operational_badges(self):
        idle_state = {
            "workspace": {"project_dir": "/tmp/app", "current_dir": "/tmp/app"},
            "model": {"display_name": "Gemini Neon (XHigh)", "effort": "xhigh"},
            "context_window": {
                "used_percentage": 28,
                "current_usage": {"input_tokens": 150_000, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0},
            },
            "quota": {"gemini-weekly": {"remaining_fraction": 0.65, "reset_in_seconds": 90_000}},
            "subagents": [{"name": "a", "status": "done"}],
            "tool_confirmation_pending": False,
        }
        adapted_herdr, _ = agy_adapter.adapt(idle_state, in_herdr=True)
        adapted_standalone, _ = agy_adapter.adapt(idle_state, in_herdr=False)
        with mock.patch.object(agy_sl, "get_repo", return_value=("/tmp/app", "main")):
            plain_herdr = _plain(agy_sl.render(adapted_herdr, cols=120, in_herdr=True))
            plain_standalone = _plain(agy_sl.render(adapted_standalone, cols=140, in_herdr=False))
            plain_wrapped = _plain(agy_sl.render(adapted_standalone, cols=56, in_herdr=False))
        self.assertEqual(plain_herdr, "▌ Gemini Neon › xhigh › [##-----] 28% 150k")
        self.assertIn("app › main › Gemini Neon › xhigh › 35% (1d", plain_standalone)
        self.assertIn("\n▌ Gemini Neon", plain_wrapped)

        active_state = {
            **idle_state,
            "cycle_mode": "plan",
            "tool_confirmation_pending": True,
            "subagents": [{"name": "a", "status": "running"}, {"name": "b", "status": "done"}],
        }
        adapted_active, _ = agy_adapter.adapt(active_state, in_herdr=True)
        with mock.patch.object(agy_sl, "get_repo", return_value=("/tmp/app", "main")):
            plain_active = _plain(agy_sl.render(adapted_active, cols=140, in_herdr=True))
        self.assertIn("plan › approve › 1 sub", plain_active)

    def test_herdr_usage_monotonic_and_throttled(self):
        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td)
            end_iso = "2030-01-01T00:00:00Z"
            with mock.patch.object(Path, "home", return_value=fake_home):
                agy_adapter.herdr_usage(
                    {"gemini-weekly": {"remaining_fraction": 0.70, "reset_time": end_iso}},
                    force=True,
                )
                first = json.loads((fake_home / ".cache/herdr-app/gemini-usage.json").read_text())
                self.assertEqual(first["gemini-weekly"]["remaining_fraction"], 0.70)

                # Higher remaining_fraction in same cycle must not regress.
                agy_adapter.herdr_usage(
                    {"gemini-weekly": {"remaining_fraction": 0.85, "reset_time": end_iso}},
                    force=True,
                )
                second = json.loads((fake_home / ".cache/herdr-app/gemini-usage.json").read_text())
                self.assertEqual(second["gemini-weekly"]["remaining_fraction"], 0.70)

                # Same value within 60s keeps observed timestamp unchanged.
                agy_adapter.herdr_usage(
                    {"gemini-weekly": {"remaining_fraction": 0.70, "reset_time": end_iso}},
                    force=True,
                )
                third = json.loads((fake_home / ".cache/herdr-app/gemini-usage.json").read_text())
                self.assertEqual(third["gemini-weekly"]["observed"], first["gemini-weekly"]["observed"])

                # Lower remaining_fraction updates.
                agy_adapter.herdr_usage(
                    {"gemini-weekly": {"remaining_fraction": 0.62, "reset_time": end_iso}},
                    force=True,
                )
                fourth = json.loads((fake_home / ".cache/herdr-app/gemini-usage.json").read_text())
                self.assertEqual(fourth["gemini-weekly"]["remaining_fraction"], 0.62)


class GitRepoTests(unittest.TestCase):
    def test_detached_head_and_cache_hit(self):
        with tempfile.TemporaryDirectory() as td:
            env = {
                **os.environ,
                "GIT_AUTHOR_NAME": "t",
                "GIT_AUTHOR_EMAIL": "t@t",
                "GIT_COMMITTER_NAME": "t",
                "GIT_COMMITTER_EMAIL": "t@t",
            }
            subprocess.run(["git", "init", td], check=True, capture_output=True)
            (Path(td) / "f").write_text("hi\n")
            subprocess.run(["git", "-C", td, "add", "f"], check=True, capture_output=True)
            subprocess.run(["git", "-C", td, "commit", "-m", "init"], check=True, capture_output=True, env=env)
            sha = subprocess.check_output(["git", "-C", td, "rev-parse", "--short", "HEAD"], text=True).strip()
            subprocess.run(["git", "-C", td, "checkout", "--detach", "HEAD"], check=True, capture_output=True)
            cache_file = Path(td) / "cache.json"
            with mock.patch.object(claude_sl, "_git_cache_path", return_value=cache_file):
                root, branch = claude_sl.get_repo(td)
                self.assertEqual(Path(root).resolve(), Path(td).resolve())
                self.assertEqual(branch, f"@{sha}")
                # Immediate second call must hit cache without spawning git.
                with mock.patch("subprocess.run", side_effect=AssertionError("expected cache hit")):
                    root2, branch2 = claude_sl.get_repo(td)
                self.assertEqual((root2, branch2), (root, branch))


if __name__ == "__main__":
    unittest.main()
