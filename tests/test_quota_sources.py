"""Decoding of the quota protocols of each CLI."""
import os
from pathlib import Path
import sys
import tempfile
import textwrap
import unittest
from unittest.mock import patch

from src import process, quota_sources as sources, settings


def native_window(used, minutes, reset):
    return dict(usedPercent=used, windowDurationMins=minutes, resetsAt=reset)


class DecodeQuota(unittest.TestCase):
    def test_codex_distinct_windows_and_alias_duplicate(self):
        legacy = dict(limitId=None, primary=native_window(80, 300, 1800000000),
                      secondary=native_window(100, 10080, 1800100000))
        payload = dict(rateLimits=legacy, ordinaryUsageAllowed=False, rateLimitsByLimitId={
            "codex": dict(primary=native_window(0, 300, 1800000100)),
            "codex_model": dict(normalModelSlug="gpt-model", primary=native_window(30, 1440, None),
                                secondary=None),
        })
        rows, verified = sources.codex_snapshot(payload, 1700000000)
        self.assertEqual(verified, set())
        self.assertEqual([(r["group"], r["window"], r["used"], r["minutes"], r["model"]) for r in rows], [
            ("codex", "primary", 0, 300, None), ("codex", "secondary", 100, 10080, None),
            ("codex_model", "primary", 30, 1440, None),
            ("subscription", "restriction", None, None, None),
        ])
        self.assertEqual(rows[-1]["status"], "rejected")
        self.assertEqual(rows[-1]["reset"], 1800100000)
        self.assertEqual(rows[0]["status"], "unknown")

    def test_codex_absent_usage_permission_does_not_authorize_recovery(self):
        payload = dict(rateLimits={"primary": native_window(0, 300, 1800000000), "secondary": None})
        rows, verified = sources.codex_snapshot(payload, 1700000000)
        self.assertEqual((rows[0]["status"], rows[0]["used"], verified), ("unknown", 0, set()))
        self.assertIsNone(sources.account_key({"userId": "user-one"}, {}))
        self.assertIsNone(sources.account_key({}, {"accountId": "workspace-one"}))

    def test_codex_reserve_uses_its_own_scope(self):
        payload = dict(ordinaryUsageAllowed=True, rateLimitsByLimitId={"base_model_inference": {
            "limitName": "gpt-reserve", "normalModelSlug": "gpt-6-luna", "primary": native_window(100, 300, None),
        }})
        rows, _ = sources.codex_snapshot(payload, 1700000000)
        self.assertEqual((rows[0]["status"], rows[0]["model"]), ("rejected", "gpt-reserve"))

    def test_codex_sparse_event_does_not_clear_bucket_restriction(self):
        event = dict(method="account/rateLimits/updated", params={"rateLimits": {
            "limitId": "codex", "rateLimitReachedType": None,
            "primary": native_window(None, 300, 1800000000000),
            "secondary": native_window(110, None, None),
        }})
        first, second = sources.events("codex", [event], 1700000000)
        self.assertEqual((first["status"], first["used"], first["reset"]), ("unknown", None, None))
        self.assertEqual((second["status"], second["minutes"]), ("unknown", None))

    def test_credits_never_count_as_included_quota(self):
        rows, verified = sources.codex_snapshot({"ordinaryUsageAllowed": True, "rateLimits": {
            "credits": {"hasCredits": True, "unlimited": False, "balance": "30"},
            "spendControlReached": False,
        }, "rateLimitResetCredits": {"availableCount": 3}}, 1700000000)
        self.assertEqual(verified, {"subscription"})
        self.assertEqual([(r["window"], r["status"], r["used"]) for r in rows], [
            ("billing-spend", "allowed", None), ("billing-credits", "rejected", None),
            ("restriction", "allowed", None),
        ])
        self.assertNotIn("30", str(rows))

    def test_claude_separate_scopes_warnings_and_paid_overage(self):
        values = [
            dict(status="allowed_warning", rateLimitType="five_hour", utilization=0.9, resetsAt=1800000000),
            dict(status="rejected", rate_limit_type="seven_day_opus", utilization=1, resets_at=1800100000),
            dict(status="allowed", rateLimitType="seven_day_sonnet", utilization=0),
            dict(status="allowed", rateLimitType="overage", utilization=0, overageEnabled=True),
            dict(status="allowed_warning", rateLimitType="future_window", utilization=None, overageEnabled=False),
        ]
        decoded = [dict(type="rate_limit_event", rate_limit_info=value) for value in values]
        rows = sources.events("claude", decoded, 1700000000)
        self.assertEqual([(r["window"], r["status"], r["used"], r["model"]) for r in rows], [
            ("five_hour", "allowed_warning", 90.0, None),
            ("seven_day_opus", "rejected", 100, "opus"),
            ("seven_day_sonnet", "allowed", 0, "sonnet"),
            ("billing", "rejected", None, None), ("billing", "allowed", None, None),
            ("future_window", "allowed_warning", None, None),
        ])
        self.assertIsNone(rows[-1]["minutes"])

    def test_missing_and_contradictory_claude_availability_stays_unknown(self):
        values = [dict(status="allowed"), dict(status="allowed", rateLimitType="seven_day", utilization=1)]
        decoded = [dict(type="rate_limit_event", rate_limit_info=value) for value in values]
        self.assertEqual([r["status"] for r in sources.events("claude", decoded, 1700000000)],
                         ["unknown", "unknown"])

    def test_claude_credits_required_refuses_included_usage(self):
        decoded = [dict(type="rate_limit_event", rate_limit_info={
            "status": "rejected", "rateLimitType": "overage", "errorCode": "credits_required",
        })]
        self.assertEqual([(r["window"], r["status"]) for r in sources.events("claude", decoded, 1700000000)],
                         [("restriction", "rejected")])


class NativeCodex(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.script = Path(temp.name, "fake_cli.py")
        self.script.write_text(textwrap.dedent('''
            import json, os, sys, time

            def receive(method, request=None):
                packet = json.loads(sys.stdin.readline())
                assert packet.get('method') == method
                assert packet.get('id') == request
                return packet.get('params')

            def result(request, payload):
                print(json.dumps(dict(id=request, result=payload)), flush=True)

            mode = os.environ.get('QUOTA_FIXTURE')
            receive('initialize', 1)
            if mode == 'timeout':
                time.sleep(20)
            result(1, {})
            receive('initialized')
            assert receive('account/read', 2) == {'refreshToken': False}
            identity = {'type': 'chatgpt', 'planType': 'plus', 'email': 'fixture@example.com'}
            if mode == 'api':
                identity['type'] = 'apiKey'
            elif mode == 'usage_based':
                identity['planType'] = 'enterprise_cbp_usage_based'
            elif mode == 'disconnected':
                identity = None
            result(2, {'account': identity, 'userId': 'user-fixture'})
            if mode in ('api', 'disconnected', 'usage_based'):
                assert not sys.stdin.read()
                sys.exit(0)
            assert receive('account/rateLimits/read', 3) == {'excludeResetCreditDetails': True}
            if mode == 'unsupported':
                print(json.dumps({'id': 3, 'error': {'code': -32601}}), flush=True)
            else:
                payload = {'accountId': mode or 'acct-one', 'ordinaryUsageAllowed': True,
                           'rateLimits': {'primary': {'usedPercent': 0}, 'secondary': None}}
                if mode == 'bare_method':
                    print(json.dumps({'id': 3, 'error': {'code': -32602}}), flush=True)
                    assert receive('account/rateLimits/read', 4) is None
                    payload.pop('ordinaryUsageAllowed')
                    result(4, payload)
                else:
                    result(3, payload)
                assert receive('account/read', 5) == {'refreshToken': False}
                result(5, {'account': identity, 'userId': 'other-user' if mode == 'changed' else 'user-fixture'})
            assert not sys.stdin.read()
        '''), encoding="utf-8")
        launch = process.launch

        def fake_cli(argv, *args, **kwargs):
            self.assertEqual(argv, [sys.executable, "app-server"])
            return launch([sys.executable, str(self.script)], *args, **kwargs)

        self.enterContext(patch.object(settings, "agent_binary", return_value=sys.executable))
        self.enterContext(patch.object(process, "launch", side_effect=fake_cli))

    def test_reads_only_account_and_quotas_and_ends_on_eof(self):
        with patch.dict(os.environ, QUOTA_FIXTURE="acct-one"):
            key, rows, verified = sources.read_codex()
        self.assertIsNotNone(key)
        self.assertNotIn("acct-one", key)
        self.assertNotIn("fixture", key)
        self.assertEqual(verified, {"codex", "subscription"})
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["used"], 0)
        with patch.dict(os.environ, QUOTA_FIXTURE="acct-two"):
            other, _, _ = sources.read_codex()
        self.assertNotEqual(key, other)

    def test_wrong_account_fails_closed_and_old_cli_remains_unknown(self):
        for mode, reason in (("api", "billing"), ("disconnected", "auth"),
                             ("usage_based", "billing"), ("unsupported", None), ("changed", "auth")):
            with self.subTest(mode=mode), patch.dict(os.environ, QUOTA_FIXTURE=mode):
                with self.assertRaises(sources.NativeReadError) as failure:
                    sources.read_codex()
                self.assertEqual(failure.exception.reason, reason)

    def test_old_cli_retries_invalid_params_with_bare_method(self):
        with patch.dict(os.environ, QUOTA_FIXTURE="bare_method"):
            _, rows, verified = sources.read_codex()
        self.assertEqual(verified, set())
        self.assertEqual((rows[0]["status"], rows[0]["used"]), ("unknown", 0))

    def test_read_timeout_does_not_leave_registered_children(self):
        previous = set(process.ACTIVE_CHILD_GROUPS)
        with patch.object(sources, "READ_TIMEOUT", 0.1), patch.dict(os.environ, QUOTA_FIXTURE="timeout"):
            with self.assertRaisesRegex(sources.NativeReadError, "timed out"):
                sources.read_codex()
        self.assertEqual(process.ACTIVE_CHILD_GROUPS, previous)


if __name__ == "__main__":
    unittest.main()
