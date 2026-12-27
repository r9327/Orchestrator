"""The report adds nothing up twice, keeps unknown values unknown, and recommends only from evidence."""
import contextlib
import io
import json
import unittest

from scripts import native_evidence as n

CLAUDE = dict(agent="claude", model="sonnet", observed_model="claude-sonnet-5-6", effort="medium", phase="implement",
              duration_seconds=15.55, exit_code=0, input_tokens=12, output_tokens=1913, cached_input_tokens=103575,
              cache_write_tokens=6215, reasoning_tokens=None, quota=[])
CODEX = dict(agent="codex", model="gpt-6.2-sol", effort="medium", phase="audit", duration_seconds=37.362, exit_code=0,
             input_tokens=81109, output_tokens=1066, cached_input_tokens=66673, cache_write_tokens=None,
             reasoning_tokens=95, quota=[dict(window="primary", before=53, after=53, change=0.0)])
RUN = dict(seconds=58.0, cpu_s=2.0, ram_mib=40, spans=dict(
    git=dict(count=46, seconds=2.8, total=2.8, child_cpu_s=2.5, child_ram_mib=8),
    provider=dict(count=2, seconds=50.0, total=50.0, child_cpu_s=6, child_ram_mib=250),
    validation=dict(count=1, seconds=.1, total=.4), delivery=dict(count=1, seconds=.1, total=1.3)))


def codes(info):
    return {row["code"] for row in n.recommendations(info)}


class Phases(unittest.TestCase):
    def test_codex_cache_is_not_counted_twice(self):
        rows = n.phases(dict(calls=[CLAUDE, CODEX], runs=[RUN]))
        self.assertEqual((rows["Audit"]["fresh"], rows["Audit"]["cache_read"]), (14436, 66673))
        self.assertEqual((rows["Développement"]["fresh"], rows["Développement"]["cache_write"]), (12, 6215))
        self.assertEqual((rows["Validation"]["seconds"], rows["Livraison"]["seconds"]), (.4, 1.3))

    def test_unknown_is_never_zero(self):
        rows = n.phases(dict(calls=[CLAUDE, dict(CLAUDE, output_tokens=None)]))
        self.assertIsNone(rows["Développement"]["output"])
        self.assertIsNone(rows["Développement"]["reasoning"])
        self.assertIsNone(rows["Validation"]["seconds"])
        self.assertIn("UNKNOWN", n.render(dict(calls=[CLAUDE])))

    def test_two_providers_in_one_phase_stay_apart(self):
        rows = n.phases(dict(calls=[CLAUDE, dict(CODEX, phase="implement")]))
        self.assertEqual({"Développement (claude)", "Développement (codex)"} & set(rows),
                         {"Développement (claude)", "Développement (codex)"})

    def test_local_operations_and_the_rest_add_up_to_the_run(self):
        rows = n.operations(dict(runs=[RUN, RUN]))
        self.assertAlmostEqual(sum(row["seconds"] for row in rows.values()), 116.0)
        self.assertEqual(rows["git"]["count"], 92)


class Recommendations(unittest.TestCase):
    def test_each_one_has_a_cause_a_proof_and_an_action(self):
        busy = dict(CLAUDE, activity=dict(steps=7, refused=3, files_read=3, files_reread=2, tools={"Read": 5}),
                    loaded=dict(tools=26, mcp_servers=0, skills=0, plugins=7, agents=6))
        rows = n.recommendations(dict(calls=[busy, dict(CLAUDE, phase="correction"), CODEX], runs=[RUN], lost_calls=1))
        self.assertLessEqual({"audit", "correction", "refused", "reread", "steps", "extensions", "lost", "quota"},
                             {row["code"] for row in rows})
        for row in rows:
            self.assertEqual(set(row), {"code", "priority", "status", "cause", "proof", "gain", "risk", "action"})
            self.assertTrue(all(row.values()), row)
            self.assertIn(row["status"], (n.FACT, n.GUESS))

    def test_nothing_is_recommended_without_its_evidence(self):
        loaded = dict(CLAUDE, loaded=dict(tools=26))  # The tools really used were not recorded.
        self.assertEqual(codes(dict(calls=[loaded])), {"quota"})
        self.assertEqual(codes(dict(calls=[])), set())

    def test_a_light_review_is_not_advised_twice(self):
        light = next(row for row in n.recommendations(dict(calls=[CLAUDE, dict(CODEX, effort="low")], runs=[RUN]))
                     if row["code"] == "audit")
        self.assertNotIn("light_audit", light["action"])

    def test_local_cost_is_reported_only_when_it_matters(self):
        self.assertNotIn("local", codes(dict(calls=[CLAUDE, CODEX], runs=[RUN])))
        slow = dict(RUN, spans=dict(RUN["spans"], tests=dict(count=1, seconds=20, total=20)))
        self.assertIn("local", codes(dict(calls=[CLAUDE, CODEX], runs=[slow])))

    def test_result_of_an_earlier_version_is_still_readable(self):
        text = n.render(dict(calls=[CLAUDE, CODEX], secondes=58.0))
        self.assertIn("| Audit | codex | gpt-6.2-sol medium |", text)
        with contextlib.redirect_stdout(io.StringIO()):
            json.dumps(n.phases(dict(calls=[CLAUDE, CODEX])))


if __name__ == "__main__":
    unittest.main()
