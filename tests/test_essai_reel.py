"""The trial must start broken, be solvable, and never launch a provider without a person."""
import contextlib
import io
import json
from pathlib import Path
import shutil
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from scripts import essai_reel as essai
from src import engine, process, routing, settings, store, validation, workspace

SOLUTIONS = {
    "calcul.py": '''from decimal import Decimal, ROUND_HALF_UP


def prix_ttc(ht, taux):
    ht, taux = Decimal(ht), Decimal(taux)
    if ht < 0 or taux < 0:
        raise ValueError("Valeur négative")
    return (ht * (1 + taux / 100)).quantize(Decimal("0.01"), ROUND_HALF_UP)
''',
    "export.py": '''import csv
import io


def exporter(lignes):
    sortie = io.StringIO(newline="")
    csv.writer(sortie, lineterminator="\\n").writerows(lignes)
    return sortie.getvalue()
''',
    "duree.py": '''import re


def minutes(texte):
    trouve = re.fullmatch(r"(?:(\\d+)h(?:(\\d{1,2})m?)?|(\\d+)m)", texte.strip().lower())
    if not trouve or int(trouve[2] or 0) > 59:
        raise ValueError(texte)
    return int(trouve[1] or 0) * 60 + int(trouve[2] or 0) + int(trouve[3] or 0)
''',
    "rapport.py": '''from duree import minutes


def total(taches):
    somme = sum(minutes(duree) for _, duree in taches)
    return f"{somme // 60}h{somme % 60:02d}"
''',
}


class RealTrial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """Prepare the trial once: twelve repositories for each test took most of the time of the suite."""
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.model = Path(temp.name).resolve() / "modèle"
        with contextlib.redirect_stdout(io.StringIO()):
            essai.prepare(cls.model, None)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve() / "essai réel"
        shutil.copytree(self.model, self.home)
        for path in (self.home / "profils").glob("*.json"):
            data = json.loads(path.read_text(encoding="utf-8"))
            data["repo"] = str(self.home / Path(data["repo"]).relative_to(self.model))
            essai.write(path, json.dumps(data, ensure_ascii=False, indent=2))

    def test_each_lot_starts_broken_and_can_be_solved(self):
        for lot, spec in essai.LOTS.items():
            with self.subTest(lot):
                before = essai.judge(self.home, lot, "claude")
                self.assertEqual((before["visibles"], before["caches"]), (False, False))
                repo = essai.paths(self.home, lot, "claude")[0]
                for name in spec["fichiers"]:
                    essai.write(repo / name, SOLUTIONS[name])
                after = essai.judge(self.home, lot, "claude")
                size = after.pop("taille")
                self.assertEqual(after, dict(visibles=True, caches=True, hors_perimetre=[], detail=[]))
                self.assertGreater(size["ajoutees"], 0)
                self.assertIsNotNone(size["decisions"])
                essai.write(repo / "autre.py", "")
                self.assertEqual(essai.judge(self.home, lot, "claude")["hors_perimetre"], ["autre.py"])

    def test_restart_archives_only_the_requested_lot(self):
        for lot in "12":
            essai.write(essai.paths(self.home, lot, "claude")[2], "{}")
        with contextlib.redirect_stdout(io.StringIO()):
            essai.prepare(self.home, "1")
        self.assertFalse(essai.paths(self.home, "1", "claude")[2].exists())
        self.assertTrue(essai.paths(self.home, "2", "claude")[2].exists())
        self.assertEqual(len(list((self.home / "archives").iterdir())), len(essai.MODES))

    def test_launch_asks_nothing_but_an_agent_of_orchestrator_cannot_start_a_trial(self):
        said = io.StringIO()
        with patch.object(essai, "isolate") as isolate, patch("builtins.input") as asked, \
                contextlib.redirect_stdout(said), patch.dict(essai.os.environ, CLAUDECODE="1", ORCHESTRATOR_CHILD="1"):
            self.assertEqual(essai.launch(self.home, ["1"], ("claude",)), 3)
            self.assertEqual(essai.defect(self.home), 3)
            isolate.assert_not_called()
            del essai.os.environ["ORCHESTRATOR_CHILD"]
            self.assertTrue(essai.allow_calls())
            self.assertEqual(essai.os.environ["ORCHESTRATOR_CLAUDE_EXTRA_USAGE_DISABLED"], "1")
        asked.assert_not_called()
        self.assertIn("aucune dépense hors abonnement", said.getvalue())

    def test_planted_defect_is_reported_only_when_the_reviewer_finds_it(self):
        from test_routing import NO_CREDITS
        for strict, code, light in ((True, 0, True), (False, 3, False)):
            seen = []

            def reviewer(agent, prompt, mode, cwd, timeout, profile, task_id, *args, **kwargs):
                self.assertEqual(mode, "research")  # The planted developer never reaches a provider.
                store.reserve_agent_calls(task_id, [agent])
                refused = strict and "str(v)" in Path(cwd, "export.py").read_text(encoding="utf-8")
                seen.append(refused)
                answer = dict(tree=json.loads(prompt.split("\n", 1)[1])["tree"], status="FAIL" if refused else "PASS",
                              findings="export.py : None est écrit au lieu d'une cellule vide" if refused else "",
                              evidence={area: "export.py checked for " + area for area in validation.AUDIT_AREAS})
                return 0, json.dumps(answer), False, {}, True
            with self.subTest(strict=strict), patch.object(essai, "allow_calls", return_value=True), \
                    patch.object(essai, "isolate"), patch.dict(essai.os.environ), \
                    patch.object(settings, "HOME", str(self.home)), \
                    patch.object(store, "USAGE_DB", str(self.home / (str(code) + ".db"))), \
                    patch.object(routing, "preflight", return_value="ready"), \
                    patch.object(routing.quota_sources, "read_codex", return_value=("account", [NO_CREDITS], ())), \
                    patch.object(engine, "execute", side_effect=reviewer), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(essai.defect(self.home, light), code)
            result = json.loads(essai.paths(self.home, "2", "defaut")[2].read_text(encoding="utf-8"))
            self.assertEqual((result["detecte"], result["controle"]["visibles"], result["controle"]["caches"]),
                             (strict, True, strict))
            self.assertEqual(seen, [True, False] if strict else [False])
            self.assertIs(result["leger"], light)  # Observed on the call, not copied from the request.

    def test_cut_review_resumes_without_asking_for_the_code_again(self):
        base, driver = self.home / "u.db", self.home / "driver.py"
        # The providers are local Python programs. The first review never answers.
        essai.write(driver, f'''import json, sys
from pathlib import Path
from unittest.mock import patch
sys.path[:0] = [{str(essai.SOURCE)!r}, {str(essai.SOURCE / "tests")!r}]
from test_routing import NO_CREDITS
from src import cli, engine, routing, settings, store, validation
settings.HOME, store.USAGE_DB = {str(self.home)!r}, {str(base)!r}
cut = Path({str(self.home / "cut")!r})


def provider(agent, prompt, mode, *_):
    if mode == "implement":
        code = "from pathlib import Path\\nfor n, t in " + repr({SOLUTIONS!r}) + ".items():\\n    if Path(n).exists(): Path(n).write_text(t, encoding='utf-8')\\n"
        code += "print(" + repr(json.dumps(dict(type="result", subtype="success", session_id="s", result="ok"))) + ")"
    elif not cut.exists():
        code = "import time; from pathlib import Path; Path(" + repr(str(cut)) + ").touch(); time.sleep(10)"
    else:
        text = json.dumps(dict(tree=json.loads(prompt.split(chr(10), 1)[1])["tree"], status="PASS", findings="",
                               evidence={{a: "duree.py checked for " + a for a in validation.AUDIT_AREAS}}))
        code = "print(" + repr(json.dumps(dict(type="item.completed", item=dict(type="agent_message", text=text)))) + ")"
        code += ";print(" + repr(json.dumps(dict(type="turn.completed"))) + ")"
    return [sys.executable, "-c", code, "--", prompt]


with patch.object(engine, "cli_command", side_effect=provider), patch.object(routing, "preflight", return_value="ready"), \\
        patch.object(routing.quota_sources, "read_codex", return_value=("account", [NO_CREDITS], ())):
    sys.exit(cli.main(sys.argv[1:]))
''')
        with patch.object(essai, "CLI", ("-B", str(driver))), patch.object(essai, "CUT_AFTER", 3), \
                patch.object(store, "USAGE_DB", str(base)), contextlib.redirect_stdout(io.StringIO()) as out:
            entry = essai.run_orchestrator(self.home, "3", {}, cut=True)
        log = essai.paths(self.home, "3", "orchestrator")[2].with_suffix(".log").read_text(encoding="utf-8")
        self.assertTrue((self.home / "cut").exists(), log)
        self.assertEqual((entry["code"], entry.get("coupure"), entry["review"]), (0, True, "independent"), log)
        self.assertEqual([call["mode"] for call in entry["calls"]], ["implement", "research"])
        self.assertEqual(entry["appels_lances"], 3)  # The lost review stays counted.
        self.assertIn("COUPURE", out.getvalue())
        self.assertTrue(essai.judge(self.home, "3", "orchestrator")["caches"])

    def test_only_a_review_without_an_answer_is_cut(self):
        waiting = dict(phase="validated")
        for code, state, cut in (("pass", waiting, False), ("import time; time.sleep(3)", waiting, True),
                                 ("import time; time.sleep(3)", dict(waiting, answer="read"), False),
                                 ("import time; time.sleep(3)", dict(waiting, audit="read"), False),
                                 ("import time; time.sleep(3)", dict(phase="integrating"), False)):
            killed, proc = [], essai.subprocess.Popen([essai.sys.executable, "-c", code])
            with self.subTest(state, code=code), patch.object(essai, "CUT_AFTER", 1), \
                    patch.object(store, "used_slots", return_value=(1, dict(codex=1))), patch.object(store, "progress", return_value=state):
                if code == "pass":
                    proc.wait()
                essai.cut_review(proc, "task", "codex", killed)
                self.assertEqual((killed, proc.wait() == 0), ([True] * cut, not cut))
        started = time.monotonic()  # The call of an earlier run does not start the delay.
        proc = essai.subprocess.Popen([essai.sys.executable, "-c", "import time; time.sleep(2)"])
        with patch.object(essai, "CUT_AFTER", 0), patch.object(store, "used_slots", return_value=(1, dict(codex=1))), \
                patch.object(store, "progress", return_value=waiting):
            essai.cut_review(proc, "task", "codex", killed := [], 1)
        self.assertEqual((killed, proc.wait()), ([], 0))
        self.assertGreater(time.monotonic() - started, 1.5)
        # An answer saved at the very moment of the stop: the lot resumes, and no cut is claimed.
        killed, proc = [], essai.subprocess.Popen([essai.sys.executable, "-c", "import time; time.sleep(60)"])
        with patch.object(essai, "CUT_AFTER", 1), patch.object(store, "used_slots", return_value=(1, dict(codex=1))), \
                patch.object(store, "progress", side_effect=[waiting, dict(waiting, answer="read")]):
            essai.cut_review(proc, "task", "codex", killed)
        self.assertEqual(killed, [False])

    def test_a_result_of_another_version_is_never_used(self):
        path = essai.paths(self.home, "1", "claude")[2]
        old = dict(fini=True, candidat="former", controle=dict(visibles=True, caches=True, hors_perimetre=[]), calls=[], review=None, secondes=1)
        essai.write(path, json.dumps(old))
        fresh = dict(code=0, reason="", calls=[], runs=[], lost_calls=0, appels_lances=1, review=None)
        with patch.object(essai, "allow_calls", return_value=True), patch.object(essai, "isolate"), patch.object(essai, "summary", return_value=0), \
                patch.object(essai, "run_direct", return_value=fresh) as run, contextlib.redirect_stdout(io.StringIO()):
            essai.launch(self.home, ["1"], ("claude",))
            essai.launch(self.home, ["1"], ("claude",))
        run.assert_called_once()  # Again for the former version, never for this one.
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["candidat"], essai.candidate())
        self.assertEqual(len(list((self.home / "archives").iterdir())), 1)
        self.assertIn("cette version", essai.overhead("1", dict(old, review="independent"), dict(old, review="independent", candidat="x")))

    def test_the_resume_waits_for_the_agent_that_a_cut_left(self):
        with tempfile.TemporaryDirectory() as repo:
            process.git(repo, "init", "-q")
            released, holding = threading.Event(), threading.Event()

            def agent():
                with workspace.developer_lock(repo):
                    holding.set()
                    time.sleep(1)
                    released.set()
            worker = threading.Thread(target=agent)
            worker.start()
            holding.wait()
            essai.wait_for_agent(repo)
            self.assertTrue(released.is_set())
            worker.join()

    def direct(self, mode, answers, light=False):
        """Run one strategy with scripted providers. Return its entry and the launched commands."""
        from test_routing import NO_CREDITS
        launched, local = [], process.run_local

        def provider(argv, cwd, *args, observe=None, **kwargs):
            if argv[0] != "cli":
                return local(argv, cwd, *args, observe=observe, **kwargs)
            launched.append(argv)
            output = "\n".join(map(json.dumps, answers.pop(0)(Path(cwd), argv[-1]))) + "\n"
            observe(output.encode())
            return 0, output, ""
        with patch.object(store, "USAGE_DB", str(self.home / "u.db")), patch.object(settings, "agent_binary", return_value="cli"), \
                patch.object(engine, "sandbox_starts", return_value=None), \
                patch.object(routing, "preflight", return_value="ready"), patch.object(settings, "MAX_SESSION_AGENT_CALLS", 6), \
                patch.object(routing.quota_sources, "read_codex", return_value=("account", [NO_CREDITS], ())), \
                patch.object(process, "run_local", side_effect=provider), patch.dict(essai.os.environ):
            return essai.run_direct(self.home, "3", mode, light), launched

    @staticmethod
    def writer(**files):
        def answer(repo, prompt):
            for name, text in (files or {"duree": SOLUTIONS["duree.py"], "rapport": SOLUTIONS["rapport.py"]}).items():
                essai.write(repo / (name + ".py"), text)
            return [dict(type="system", subtype="init", model="claude-sonnet-5-6", session_id="s", plugins=[]),
                    dict(type="result", subtype="success", session_id="s", result="ok", usage=dict(input_tokens=3, output_tokens=4))]
        return answer

    @staticmethod
    def reviewer(issue=""):
        def answer(repo, prompt):
            tree = json.loads(prompt.split("\n", 1)[1])["tree"]
            text = json.dumps(dict(tree=tree, status="FAIL" if issue else "PASS", findings=issue,
                                   evidence={area: "duree.py checked for " + area for area in validation.AUDIT_AREAS}))
            return [dict(type="item.completed", item=dict(type="agent_message", text=text)),
                    dict(type="turn.completed", usage=dict(input_tokens=9, cached_input_tokens=5, output_tokens=1))]
        return answer

    def test_direct_call_uses_the_same_economical_choice(self):
        entry, [argv] = self.direct("claude", [self.writer()])
        self.assertEqual(argv[argv.index("--model") + 1:][:3], ["sonnet", "--effort", "medium"])
        self.assertIn("--allowedTools=Bash(python:*),PowerShell(python:*)", argv)
        [call] = entry["calls"]
        self.assertEqual((entry["code"], call["observed_model"], call["loaded"], call["input_tokens"]),
                         (0, "claude-sonnet-5-6", {"plugins": 0}, 3))
        self.assertIn("provider", entry["runs"][0]["spans"])

    def test_reviewed_strategy_gives_the_same_audit_contract_without_the_engine(self):
        entry, launched = self.direct("manuel", [self.writer(), self.reviewer()])
        self.assertEqual((entry["code"], entry["review"], [c["phase"] for c in entry["calls"]]),
                         (0, "independent", ["implement", "audit"]))
        self.assertFalse([part for part in launched[0] if part.startswith("--allowedTools=")])
        self.assertTrue(launched[1][-1].startswith("Read-only technical audit. Inspect the supplied diff"))
        self.assertTrue(essai.judge(self.home, "3", "manuel")["caches"])

    def test_reviewed_strategy_pays_for_its_corrections(self):
        wrong = self.writer(duree=SOLUTIONS["duree.py"].replace("> 59", "> 99"), rapport=SOLUTIONS["rapport.py"])
        entry, launched = self.direct("manuel", [wrong, self.reviewer("duree.py : 1h60 accepté"), self.writer(),
                                                 self.reviewer()], light=True)
        self.assertEqual([c["phase"] for c in entry["calls"]], ["implement", "light_audit", "correction", "audit"])
        self.assertIn("1h60 accepté", launched[2][-1])
        self.assertIn("--resume", launched[2])
        self.assertEqual((entry["code"], entry["appels_lances"]), (0, 4))

    def test_reviewed_strategy_stops_at_the_budget(self):
        entry, launched = self.direct("manuel", [self.writer(duree="x = 1\n") for _ in range(9)])
        self.assertEqual((entry["code"], len(launched)), (3, 6))
        self.assertIn("6/6", entry["reason"])

    def test_overhead_needs_the_same_roles_and_two_deliveries(self):
        def data(seconds, effort="medium", **more):
            return dict(dict(fini=True, candidat=essai.candidate(), review="independent", secondes=seconds, controle=good,
                             calls=[dict(agent="codex", phase="audit", model="m", effort=effort)]), **more)
        good = dict(visibles=True, caches=True, hors_perimetre=[])
        self.assertIn("+3.0 s, +0 appel(s)", essai.overhead("3", data(50), data(53)))
        for other in (data(53, "low"), data(53, fini=False), data(53, lost_calls=1), data(53, review=None), data(53, candidat=None), data(53, candidat="former"),
                      data(53, controle=dict(good, caches=False)), data(53, controle=dict(good, visibles=False)),
                      data(53, controle=dict(good, hors_perimetre=["x"]))):
            self.assertIn("non comparable", essai.overhead("3", data(50), other))
        self.assertEqual(essai.overhead("3", None, data(1)), "")

    def test_compare_uses_the_light_review_only_after_it_found_the_defect(self):
        for seen, used in ((True, True), (True, False), (False, True)):
            def planted(home, light):
                self.assertTrue(light)
                essai.write(essai.paths(home, "2", "defaut")[2], json.dumps(dict(candidat=essai.candidate(), detecte=seen, leger=used)))
            with patch.object(essai, "verify", return_value=0), patch.object(essai, "allow_calls", return_value=True), \
                    patch.object(essai, "defect", side_effect=planted), patch.object(essai, "launch", return_value=0) as launch, \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(essai.compare(self.home, "3"), 0)
            launch.assert_called_once_with(self.home, ["3"], essai.MODES, light=seen and used)
            essai.paths(self.home, "2", "defaut")[2].unlink()
        limit = json.loads((self.home / "config/agent-orchestrator/config.json").read_text(encoding="utf-8"))
        self.assertEqual(limit, {"max_task_calls": 4})

    def test_compare_stops_when_calls_are_refused(self):
        with patch.object(essai, "verify", return_value=0), patch.object(essai, "allow_calls", return_value=False), \
                patch.object(essai, "defect") as defect, patch.object(essai, "launch") as launch, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(essai.compare(self.home, "3"), 3)
        defect.assert_not_called()
        launch.assert_not_called()

    @unittest.skipUnless(essai.os.name == "nt", "Windows job objects")
    def test_resources_include_child_processes(self):
        measure = essai.Resources()
        essai.subprocess.run([essai.sys.executable, "-c", "x = bytearray(150 * 2**20)\nfor i in range(3 * 10**6): pass"])
        used = measure.read()
        self.assertGreater(used["ram_mio"], 150)
        self.assertGreater(used["cpu_s"], 0)

    def test_committed_file_outside_the_lot_is_reported(self):
        repo = essai.paths(self.home, "1", "orchestrator")[0]
        essai.write(repo / "autre.py", "")
        essai.git(repo, "add", ".")
        essai.git(repo, "commit", "-qm", "x")
        self.assertEqual(essai.judge(self.home, "1", "orchestrator")["hors_perimetre"], ["autre.py"])

    def test_cached_claude_input_is_counted(self):
        path = essai.paths(self.home, "1", "claude")[2]
        essai.write(path, json.dumps(dict(fini=True, secondes=1, controle=dict(caches=True, hors_perimetre=[]),
            calls=[dict(agent="claude", input_tokens=5, output_tokens=7, cached_input_tokens=100)])))
        with contextlib.redirect_stdout(io.StringIO()) as out:
            essai.summary(self.home)
        self.assertIn("| 112 | 0 |", out.getvalue())

    def test_a_missing_counter_makes_the_total_a_lower_bound(self):
        path = essai.paths(self.home, "1", "claude")[2]
        call = dict(agent="claude", input_tokens=5, output_tokens=7, cached_input_tokens=100, cache_write_tokens=0)
        essai.write(path, json.dumps(dict(fini=True, secondes=1, controle=dict(caches=True, hors_perimetre=[]),
            calls=[call, dict(call, output_tokens=None)])))
        with contextlib.redirect_stdout(io.StringIO()) as out:
            essai.summary(self.home)
        self.assertIn("| >= 112 (1/2) | 0 |", out.getvalue())


if __name__ == "__main__":
    unittest.main()
