"""The report adds nothing up twice, keeps unknown values unknown, and recommends only from evidence."""
import contextlib
import io
import json
import threading
import time
import unittest

from scripts import native_evidence as n
from src import metrics

CLAUDE = dict(agent="claude", model="sonnet", observed_model="claude-sonnet-5-6", effort="medium", phase="implement",
              duration=15.55, duration_seconds=15.55, exit_code=0, input_tokens=12, output_tokens=1913, cached_input_tokens=103575,
              cache_write_tokens=6215, reasoning_tokens=None, quota=[])
CODEX = dict(agent="codex", model="gpt-6.2-sol", effort="medium", phase="audit", duration=37.362, duration_seconds=37.362, exit_code=0,
             input_tokens=81109, output_tokens=1066, cached_input_tokens=66673, cache_write_tokens=None,
             reasoning_tokens=95, quota=[dict(window="primary", before=53, after=53, change=0.0)])
RUN = dict(seconds=58.0, rest=5.0, cpu_s=2.0, ram_mib=40, spans=dict(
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

    def test_a_codex_total_does_not_need_the_cache_detail(self):
        self.assertEqual(n.spent(CODEX), 82175)
        self.assertEqual(n.spent(dict(CODEX, cached_input_tokens=None)), 82175)
        self.assertIsNone(n.spent(dict(CODEX, input_tokens=None)))

    def test_zero_unknown_and_partial_stay_apart(self):
        info = dict(calls=[dict(CLAUDE, cache_write_tokens=0), dict(CLAUDE, cache_write_tokens=0, output_tokens=None)])
        row = n.phases(info)["Développement"]
        self.assertEqual((row["cache_write"], row["output"], row["reasoning"]), (0, 1913, None))
        self.assertEqual(row["partial"], {"output": 1, "tokens": 1})
        self.assertIsNone(n.phases(info)["Validation"]["seconds"])
        text = n.render(info)
        self.assertIn("| 0 | UNKNOWN | >= 1913 (1/2) |", text)

    def test_two_providers_or_models_in_one_phase_stay_apart(self):
        rows = n.phases(dict(calls=[CLAUDE, dict(CLAUDE, model="opus", effort="high"), dict(CODEX, phase="implement")]))
        self.assertEqual([(row["agent"], row["model"], row["calls"]) for row in rows.values() if row["agent"] != "local"],
                         [("claude", "sonnet medium", 1), ("claude", "opus high", 1), ("codex", "gpt-6.2-sol medium", 1)])

    def test_an_interrupted_call_is_counted_and_named(self):
        info = dict(calls=[CLAUDE, dict(CLAUDE, exit_code=124, timed_out=1)])
        self.assertEqual((n.phases(info)["Développement"]["calls"], n.phases(info)["Développement"]["failed"]), (2, 1))
        self.assertIn("| 2 dont 1 en échec |", n.render(info))

    def test_the_text_sent_is_separate_from_the_tokens(self):
        self.assertEqual(n.phases(dict(calls=[dict(CODEX, prompt_chars=3500)]))["Audit"]["prompt_chars"], 3500)

    def test_local_operations_and_the_rest_add_up_to_the_run(self):
        rows = n.operations(dict(runs=[RUN, RUN]))
        self.assertAlmostEqual(sum(row["seconds"] for row in rows.values()), 116.0)
        self.assertEqual(rows["git"]["count"], 92)


    def test_an_audit_after_a_correction_is_a_counter_audit(self):
        calls = [dict(CLAUDE, phase=phase, lot=int(number > 6)) for number, phase in enumerate((
            "plan", "implement", "correction", "audit", "correction", "light_audit", "audit", "implement", "audit", "escalation", "audit"))]
        self.assertEqual(n.labels(calls), ["Planification", "Développement", "Correction", "Audit", "Correction", "Contre-audit", "Contre-audit",
                                           "Développement", "Audit", "Correction", "Contre-audit"])
        self.assertEqual(n.phases(dict(calls=calls))["Contre-audit"]["calls"], 3)

    def test_a_lot_written_ahead_does_not_hide_the_counter_audit_of_another(self):
        calls = [dict(CLAUDE, phase=phase, lot=lot) for phase, lot in (("audit", 0), ("implement", 1), ("correction", 0), ("audit", 0), ("audit", 1))]
        self.assertEqual(n.labels(calls)[-2:], ["Contre-audit", "Audit"])
        resumed = [dict(CLAUDE, phase="audit"), dict(CLAUDE, phase="correction", lot=0), dict(CLAUDE, phase="audit", lot=0)]
        self.assertEqual(n.labels(resumed)[-1], "Audit (rang inconnu)")  # The first one comes from an older version.
        self.assertEqual(n.labels([*resumed, *resumed[1:]])[-1], "Contre-audit")
        self.assertEqual(n.labels([resumed[0], dict(CLAUDE, phase="implement", lot=1), dict(CLAUDE, phase="audit", lot=1)])[-1], "Audit")

    def test_the_lots_of_an_older_version_are_not_guessed(self):
        calls = [dict(CLAUDE, phase=phase) for phase in ("implement", "implement", "audit", "correction", "audit")]
        self.assertEqual(n.labels(calls), ["Développement", "Développement", "Audit", "Correction", "Audit (rang inconnu)"])
        self.assertEqual(n.labels(calls[1:])[-1], "Contre-audit")  # One lot only.

    def test_lots_that_overlap_leave_no_negative_time(self):
        run = dict(seconds=30, spans=dict(provider=dict(count=2, seconds=20.0, total=20.0)))
        self.assertNotIn("moteur", n.operations(dict(runs=[run])))  # An older run: nothing tells that they overlapped.
        self.assertEqual(n.operations(dict(runs=[dict(run, rest=20.0)]))["moteur"]["seconds"], 20.0)

    def test_the_advice_never_promises_more_than_the_wall_time(self):
        run = dict(seconds=30, rest=20, spans=dict(validation=dict(count=2, seconds=20.0, total=20.0, wall=10.0)))
        text = next(row for row in n.recommendations(dict(calls=[CLAUDE], runs=[dict(run, rest=1)])) if row["code"] == "local")
        self.assertIn("validation : 10.0 s sur 30.0 s", text["proof"])

    def test_the_time_without_any_operation_is_measured(self):
        metrics.start()
        both = threading.Barrier(2)

        def work(name):
            with metrics.span(name):
                both.wait()
                time.sleep(.2)
        threads = [threading.Thread(target=work, args=(name,)) for name in ("one", "two")]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        time.sleep(.1)
        found = metrics.report()
        self.assertGreaterEqual(found["rest"], .09)
        self.assertLessEqual(found["rest"], found["seconds"] - .19)

    def test_the_first_audit_of_each_lot_is_not_a_second_try(self):
        calls = [dict(CODEX, lot=0), dict(CODEX, lot=1)]
        self.assertNotIn("correction", codes(dict(calls=calls)))
        self.assertIn("correction", codes(dict(calls=[*calls, dict(CLAUDE, phase="correction", lot=1)])))

    def test_the_quota_is_a_sum_of_known_changes(self):
        moved, blind = dict(window="primary", change=2.0), dict(window="primary", change=None)
        self.assertEqual(n.quota([dict(CODEX, quota=[moved]), dict(CODEX, quota=[blind])]), "codex primary +2 (1/2)")
        self.assertEqual(n.quota([dict(CODEX, quota=[blind])]), "codex primary UNKNOWN")
        self.assertEqual(n.quota([CLAUDE]), "UNKNOWN")
        both = [dict(moved, group="codex"), dict(moved, group="reserve", change=1)]  # Two counters of one call.
        self.assertEqual(n.quota([dict(CODEX, quota=both), dict(CODEX, quota=[])]), "codex primary +2 (1/2), codex reserve primary +1 (1/2)")

    def test_a_comparison_separates_equivalent_roles_from_the_others(self):
        text = n.compare(dict(calls=[CLAUDE, CODEX], audit=True), dict(audit=True, calls=[
            dict(CLAUDE, observed_model="other"), dict(CODEX, duration_seconds=18.681), dict(CODEX, model="spare", output_tokens=None),
            dict(CLAUDE, phase="correction")]))
        rows = {" ".join(line.strip("| ").split(" | ")[:2]): line for line in text.splitlines()}
        self.assertIn("modèle observé incomplet | 1 / 1 (+0 %) | 37.4 / 18.7 (-50 %)", rows["Audit codex gpt-6.2-sol medium"])
        self.assertIn("| équivalents |", n.compare(dict(calls=[CLAUDE]), dict(calls=[CLAUDE])))
        mixed = dict(calls=[CLAUDE, dict(CLAUDE, observed_model="spare")])
        self.assertIn("indicatif : plusieurs modèles observés", n.compare(mixed, mixed))
        self.assertIn("absente d'un côté | - / 1", rows["Audit codex spare medium"])
        self.assertIn("indicatif : modèles observés différents", rows["Développement claude sonnet medium"])
        self.assertIn("absente d'un côté", rows["Correction claude sonnet medium"])
        self.assertIn("niveaux de travail différents", n.compare(dict(calls=[CODEX]), dict(calls=[dict(CODEX, phase="light_audit")])))
        written = n.compare(dict(calls=[CLAUDE], audit=True), dict(calls=[dict(CLAUDE, cache_write_tokens=12430)], audit=True))
        self.assertIn("6215 / 12430 (+100 %)", written)
        partial = n.compare(dict(calls=[CODEX, dict(CODEX, output_tokens=None)]), dict(calls=[CODEX]))
        self.assertIn(">= 1066 (1/2) / 1066 |", partial)

    def test_a_duration_that_could_hold_the_reading_of_the_quota_is_not_compared(self):
        former = {name: value for name, value in CODEX.items() if name != "duration"}
        text = n.compare(dict(calls=[former], audit=True), dict(calls=[dict(CODEX, duration_seconds=18.681)], audit=True))
        self.assertIn("37.4 / 18.7 |", text)
        self.assertIn("Écart de durée non calculé", text)

    def test_an_unproven_task_saves_nothing(self):
        whole = dict(calls=[CLAUDE, CLAUDE], audit=True, lost_calls=0)
        for other in (dict(calls=[CLAUDE], audit=False), dict(calls=[CLAUDE], audit=True, lost_calls=1)):
            text = n.compare(whole, other)
            self.assertNotIn("%)", text)
            self.assertIn("Écarts non calculés", text)
        self.assertIn("2 / 1 (-50 %)", n.compare(whole, dict(calls=[CLAUDE], audit=True, lost_calls=0)))

    def test_a_new_plan_does_not_hide_the_counter_audit(self):
        calls = [dict(CLAUDE, phase=phase, lot=0) for phase in ("plan", "implement", "audit", "plan", "correction", "audit")]
        self.assertEqual(n.labels(calls)[-1], "Contre-audit")

    def test_each_call_names_the_cost_of_its_program(self):
        rows = n.phases(dict(calls=[dict(CLAUDE, child_cpu_s=2.0, child_ram_mib=300), dict(CLAUDE, child_cpu_s=1.5, child_ram_mib=200), CODEX]))
        self.assertEqual((rows["Développement"]["child_cpu_s"], rows["Développement"]["child_ram_mib"], rows["Audit"]["child_cpu_s"]), (3.5, 300, None))
        metrics.start()
        with metrics.span("provider") as cost:
            metrics.child(1.23456, 3 * 2**20)
        self.assertEqual(cost, dict(child_cpu_s=1.235, child_ram_mib=3))

    def test_a_declared_total_is_not_lost(self):
        old = dict(agent="codex", model="old", phase="audit", total_tokens=5000, duration_seconds=1)
        self.assertEqual(n.phases(dict(calls=[old]))["Audit"]["tokens"], 5000)
        self.assertEqual(n.phases(dict(calls=[CODEX]))["Audit"]["tokens"], 82175)

    def test_calls_that_ran_at_once_share_one_change_of_quota(self):
        def call(begin, end, change):
            return dict(CODEX, quota=[dict(window="primary", before_at=begin, after_at=end, change=change)])
        self.assertEqual(n.quota([call(1, 5, 4.0), call(1, 5, 4.0)]), "codex primary +4 (2/2)")
        self.assertEqual(n.quota([call(1, 5, 4.0), call(5, 9, 1.0)]), "codex primary +5 (2/2)")
        self.assertEqual(n.quota([call(1, 5, 4.0), call(3, 9, 1.0)]), "codex primary UNKNOWN")

    def test_every_line_of_the_table_has_the_same_width(self):
        lines = n.render(dict(calls=[CLAUDE, CODEX], runs=[RUN])).split("\n\n")[0].splitlines()
        self.assertEqual({line.count("|") for line in lines}, {lines[0].count("|")})


class Recommendations(unittest.TestCase):
    def test_a_silent_tool_is_named(self):
        run = dict(RUN, spans={"ast-grep failed": dict(count=2, seconds=0.0, total=0.0)})
        self.assertIn("ast-grep : 2 fois", n.render(dict(calls=[CLAUDE], runs=[run])))
        run["spans"] = {"ast-grep skipped": run["spans"]["ast-grep failed"]}
        self.assertIn("Découper le changement", n.render(dict(calls=[CLAUDE], runs=[run])))
        run["spans"] = {"gitleaks failed": run["spans"]["ast-grep skipped"]}
        self.assertIn("vérifier le programme", n.render(dict(calls=[CLAUDE], runs=[run])))
        self.assertIn("vérifier le programme", n.render(dict(calls=[], runs=[run])))  # Stopped before any call.
        self.assertIn("vérifier le programme", n.render(dict(calls=[CLAUDE], runs=[run], audit=True)))  # A later check failed.
        self.assertIn("sauf si gitleaks a été désactivé", n.render(dict(calls=[CLAUDE], runs=[run], audit=True, sha="1")))

    def test_calls_that_overlap_promise_no_time(self):
        run = dict(RUN, spans=dict(provider=dict(count=2, seconds=100.0, total=100.0, wall=60.0)))
        [row] = [row for row in n.recommendations(dict(calls=[CLAUDE, CODEX], runs=[run])) if row["code"] == "audit"]
        self.assertEqual((row["status"], row["gain"][:7]), (n.GUESS, "UNKNOWN"))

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
        self.assertIn("| Audit | codex | gpt-6.2-sol medium | - | 1 |", text)
        with contextlib.redirect_stdout(io.StringIO()):
            json.dumps(n.phases(dict(calls=[CLAUDE, CODEX])))


if __name__ == "__main__":
    unittest.main()
