import os
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from unittest.mock import patch

from src import quota_state


def observation(window, observed, *, group="subscription", status="allowed", used=None,
                reset=None, minutes=None, model=None):
    return dict(group=group, window=window, status=status, used=used, reset=reset,
                minutes=minutes, model=model, observed=observed, source="fixture")


class QuotaStateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(patch.dict(os.environ))
        for variable in ("CODEX_HOME", "CLAUDE_CONFIG_DIR"):
            os.environ.pop(variable, None)
        self.enterContext(patch.object(quota_state.bridge, "USAGE_DB", os.path.join(temp.name, "usage.db")))

    def test_partial_and_out_of_order_updates_leave_other_windows_blocked(self):
        save = quota_state.save
        save("codex", [
            observation("5h", 10, reset=20, used=100, status="rejected", minutes=300),
            observation("week", 10, reset=100, used=100, status="rejected", minutes=10080),
            observation("day", 10, used=None, minutes=1440),
        ])
        save("codex", [
            observation("5h", 21, reset=31, used=0, minutes=300),
            observation("week", 21, status="unknown"),
        ])
        save("codex", [observation("week", 9, reset=100, used=4)])
        save("codex", [observation("week", 10, reset=100, used=4)])
        save("codex", [observation("week", 22, reset=99, used=4)])
        by_window = {row["window"]: row for row in quota_state.read("codex")}
        self.assertEqual(by_window["5h"]["used"], 0)
        self.assertEqual(by_window["week"]["status"], "rejected")
        self.assertEqual(by_window["week"]["observed"], 10)
        self.assertIsNone(by_window["day"]["used"])
        self.assertEqual(by_window["day"]["minutes"], 1440)

    def test_model_scope_survives_partial_metadata(self):
        quota_state.save("claude", [
            observation("seven_day_opus", 10, status="rejected", model="opus"),
            observation("seven_day_sonnet", 10, model="sonnet"),
        ])
        quota_state.save("claude", [observation("seven_day_opus", 12, status="rejected")])
        opus, sonnet = quota_state.read("claude")
        self.assertEqual((opus["model"], opus["status"]), ("opus", "rejected"))
        self.assertEqual((sonnet["model"], sonnet["status"]), ("sonnet", "allowed"))

    def test_numeric_measurement_without_permission_cannot_clear_rejection(self):
        quota_state.save("codex", [
            observation("5h", 10, reset=20, used=100, status="rejected"),
            observation("week", 10, reset=100, used=50),
        ])
        quota_state.save("codex", [
            observation("5h", 21, reset=40, used=0, status="unknown"),
            observation("week", 21, reset=100, used=70, status="unknown"),
        ])
        hourly, weekly = quota_state.read("codex")
        self.assertEqual((hourly["status"], hourly["used"], hourly["observed"]), ("rejected", 100, 10))
        self.assertEqual((weekly["status"], weekly["used"], weekly["observed"]), ("unknown", 70, 21))

    def test_claim_is_atomic_and_tolerates_clock_correction(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: quota_state.claim("codex", 100, 30), range(20)))
        self.assertEqual(sum(results), 1)
        self.assertFalse(quota_state.claim("codex", 129, 30))
        self.assertTrue(quota_state.claim("codex", 130, 30))
        self.assertTrue(quota_state.claim("codex", 2, 30))
        self.assertFalse(quota_state.claim("codex", 2, 30))
        self.assertTrue(quota_state.claim("claude", 2, 30))

    def test_provider_profiles_isolate_state_and_share_canonical_claims(self):
        primary = os.path.join(os.path.dirname(quota_state.bridge.USAGE_DB), "primary")
        alternate = os.path.join(os.path.dirname(primary), "alternate")
        quota_state.save("codex", [observation("week", 10, status="rejected")])
        quota_state.save("claude", [observation("week", 10)])
        self.assertEqual(quota_state.storage_scope("codex"), "codex")
        with patch.dict(os.environ, CODEX_HOME=primary):
            self.assertEqual([row["agent"] for row in quota_state.read()], ["claude"])
            self.assertTrue(quota_state.claim("codex", 10, 30))
            quota_state.save("codex", [observation("5h", 10)], account="same-provider-id", snapshot_started=10)
            self.assertNotIn(primary, quota_state.storage_scope("codex"))
        with patch.dict(os.environ, CODEX_HOME=os.path.join(primary, ".")):
            self.assertFalse(quota_state.claim("codex", 11, 30))
            self.assertEqual([row["window"] for row in quota_state.read("codex")], ["5h"])
        with patch.dict(os.environ, CODEX_HOME=alternate, CLAUDE_CONFIG_DIR=alternate):
            self.assertEqual(quota_state.read(), [])
            self.assertTrue(quota_state.claim("codex", 11, 30))
        self.assertEqual(quota_state.read("codex")[0]["status"], "rejected")

    def test_fresh_claim_is_read_only_even_during_another_write(self):
        quota_state.claim("codex", 100, 30)
        path = quota_state.bridge.USAGE_DB

        def open_without_wait(path_override=None):
            return closing(sqlite3.connect(path_override or path, timeout=0))

        with quota_state.bridge.open_db() as writer, writer:
            writer.execute("BEGIN IMMEDIATE")
            with patch.object(quota_state.bridge, "open_db", side_effect=open_without_wait):
                self.assertFalse(quota_state.claim("codex", 101, 30))

    def test_account_races_and_unknown_account_events(self):
        quota_state.save("codex", [observation("week", 11, status="rejected")],
                         account="first", snapshot_started=10)
        quota_state.save("codex", [observation("5h", 21)], account="second", snapshot_started=20)
        quota_state.save("codex", [observation("week", 22, status="rejected")],
                         account="first", snapshot_started=19)
        quota_state.save("codex", [observation("day", 23, status="rejected")], snapshot_started=19)
        self.assertEqual([row["window"] for row in quota_state.read("codex")], ["5h"])
        quota_state.save("codex", [observation("5h", 24, status="allowed_warning")], snapshot_started=23)
        self.assertEqual(quota_state.read("codex")[0]["status"], "allowed_warning")
        quota_state.save("codex", [], account="first", snapshot_started=25)
        self.assertEqual([row["window"] for row in quota_state.read("codex")], ["week"])

    def test_unidentified_native_read_cannot_unblock_a_known_account(self):
        quota_state.save("codex", [
            observation("5h", 10, reset=20, status="rejected"),
            observation("unscoped", 10, reset=20, status="rejected"),
        ], account="known", snapshot_started=10)
        exposed = [
            dict(observation("5h", 21, reset=40, used=0), source="codex_account_read"),
            dict(observation("billing", 21, status="rejected"), source="codex_account_read"),
        ]
        quota_state.save("codex", exposed, snapshot_started=21, verified_groups=("subscription",))
        hourly, billing, generic = quota_state.read("codex")
        self.assertEqual([(row["window"], row["status"]) for row in (hourly, billing, generic)],
                         [("5h", "rejected"), ("billing", "rejected"), ("unscoped", "rejected")])

    def test_migration_preserves_rejection_and_independent_technical_records(self):
        with quota_state.bridge.open_db() as db, db:
            db.execute("CREATE TABLE availability(agent TEXT PRIMARY KEY, reason TEXT, reset REAL, observed REAL)")
            db.executemany("INSERT INTO availability VALUES(?,?,?,?)", [
                ("codex", "quota", 20, 10), ("claude", "network", None, 12),
            ])
        rows = quota_state.read()
        self.assertEqual([(row["agent"], row["status"], row["reset"]) for row in rows],
                         [("codex", "rejected", 20)])
        with quota_state.bridge.open_db() as db:
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='quota_windows'").fetchone())
        quota_state.save("codex", [observation("5h", 19)], account="known",
                         snapshot_started=19, verified_groups=("subscription",))
        self.assertEqual([row["window"] for row in quota_state.read()], ["5h", "legacy"])
        quota_state.save("codex", [observation("5h", 21)], account="known", snapshot_started=21)
        self.assertEqual([row["window"] for row in quota_state.read()], ["5h", "legacy"])
        quota_state.save("codex", [observation("5h", 22)], account="known",
                         snapshot_started=22, verified_groups=("subscription",))
        self.assertEqual([row["window"] for row in quota_state.read()], ["5h"])
        with quota_state.bridge.open_db() as db:
            self.assertEqual(db.execute("SELECT reason FROM availability WHERE agent='claude'").fetchone(),
                             ("network",))

    def test_authorized_read_does_not_clear_undated_or_newer_rejection(self):
        quota_state.save("codex", [observation("unscoped", 20, reset=18, status="rejected")])
        quota_state.save("codex", [observation("5h", 21)], snapshot_started=19,
                         verified_groups=("subscription",))
        self.assertEqual([row["window"] for row in quota_state.read()], ["5h", "unscoped"])
        quota_state.save("codex", [observation("unscoped", 22, status="rejected")])
        quota_state.save("codex", [observation("5h", 23)], snapshot_started=23,
                         verified_groups=("subscription",))
        self.assertEqual([row["window"] for row in quota_state.read()], ["5h", "unscoped"])

    def test_first_identity_preserves_anonymous_rejections_and_discards_positive_data(self):
        quota_state.save("claude", [
            observation("5h", 10), observation("restriction", 10, status="rejected"),
        ])
        quota_state.save("claude", [], account="known", snapshot_started=11)
        quota_state.save("claude", [
            observation("restriction", 12, status="allowed_warning"),
        ], snapshot_started=12)
        self.assertEqual([(row["window"], row["status"]) for row in quota_state.read()],
                         [("restriction", "rejected")])

    def test_invalid_numbers_remain_missing(self):
        quota_state.save("codex", [
            observation("5h", 10, used=False, reset=1_800_000_000_000),
            observation("week", 10, used=float("nan"), reset=float("inf")),
            observation("day", float("inf"), used=50),
        ])
        rows = quota_state.read("codex")
        self.assertEqual([row["window"] for row in rows], ["5h", "week"])
        self.assertTrue(all(row["used"] is None and row["reset"] is None for row in rows))
