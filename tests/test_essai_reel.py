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

from fixtures import NO_CREDITS
from scripts import essai_reel as essai
from src import cli, engine, process, routing, settings, store, validation, workspace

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
    "texte.py": '''def raccourcir(texte, limite, suite="..."):
    if len(texte) <= limite:
        return texte
    if limite < len(suite):
        raise ValueError(limite)
    return texte[:limite - len(suite)] + suite
''',
    "articles.py": '''from typing import NamedTuple


class Article(NamedTuple):
    nom: str
    centimes: int
    quantite: int
    remise: int = 0


def creer(nom, centimes, quantite, remise=0):
    if centimes < 0 or quantite < 1 or not 0 <= remise <= 100:
        raise ValueError(nom)
    return Article(nom, centimes, quantite, remise)
''',
    "lecture.py": '''from articles import creer


def lire(texte):
    articles = []
    for ligne in texte.splitlines():
        if ligne.strip():
            nom, centimes, quantite, *reste = ligne.split(";")
            if len(reste) > 1:
                raise ValueError(ligne)
            articles.append(creer(nom.strip(), int(centimes), int(quantite), *map(int, reste)))
    return articles
''',
    "panier.py": '''def montant(article):
    return article.centimes * article.quantite * (100 - article.remise) // 100


def total(articles):
    return sum(montant(article) for article in articles)
''',
    "facture.py": '''from panier import montant, total


def euros(centimes):
    return f"{centimes // 100}.{centimes % 100:02d} EUR"


def ligne(article):
    fin = f" (-{article.remise} %)" if article.remise else ""
    return f"{article.nom} x{article.quantite} : {euros(montant(article))}{fin}"


def facture(articles):
    return "\\n".join([*map(ligne, articles), "Total : " + euros(total(articles))])
''',
    "journal.py": '''import re


def analyser(ligne):
    trouve = re.fullmatch(r"([01][0-9]|2[0-3]):([0-5][0-9]) (INFO|ALERTE|ERREUR) (.*)", ligne)
    if not trouve or not trouve[4].strip():
        raise ValueError(ligne)
    return int(trouve[1]) * 60 + int(trouve[2]), trouve[3], trouve[4].strip()
''',
    "bilan.py": '''from collections import Counter

from journal import analyser


def resumer(lignes):
    return dict(Counter(analyser(ligne)[1] for ligne in lignes if ligne.strip()))
''',
}
TESTS = {  # What the developer of the lot adds to the tests.
    "4": ("tests/test_visible.py", "\n    def test_suite(self):\n        self.assertEqual(raccourcir('abcd', 3, suite='~'), 'ab~')\n"),
    "6": ("tests/test_bilan.py", "import unittest\nfrom bilan import resumer\n\n\nclass Bilan(unittest.TestCase):\n"
                                 "    def test_vide(self):\n        self.assertEqual(resumer([]), {})\n")}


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
                mode = spec.get("modes", ("claude",))[0]
                before = essai.judge(self.home, lot, mode)
                self.assertEqual((before["visibles"], before["caches"]), (spec.get("depart") == 0, False))
                repo = essai.paths(self.home, lot, mode)[0]
                for name in spec["fichiers"]:
                    essai.write(repo / name, SOLUTIONS[name])
                if lot in TESTS:
                    name, added = TESTS[lot]
                    essai.write(repo / name, ((repo / name).read_text(encoding="utf-8") if (repo / name).exists() else "") + added)
                after = essai.judge(self.home, lot, mode)
                size = after.pop("taille")
                self.assertEqual(after, dict(visibles=True, caches=True, hors_perimetre=[], detail=[]))
                self.assertGreater(size["ajoutees"], 0)
                self.assertIsNotNone(size["decisions"])
                essai.write(repo / "autre.py", "")
                self.assertEqual(essai.judge(self.home, lot, mode)["hors_perimetre"], ["autre.py"])

    def test_the_total_is_read_again_before_each_call_and_stops_before_the_ceiling(self):
        def call(agent, mode, used, reserve=True):
            if reserve:
                store.reserve_agent_calls("t", [agent])
            if used is not None:
                store.store_usage("t", agent, "m", mode, 0, False, 1.0, dict(input_tokens=used - 1, cached_input_tokens=0, cache_write_tokens=0, output_tokens=1))
        made = []

        def execute(agent, task, mode):
            made.append(mode)
            return "answered"
        with patch.object(store, "USAGE_DB", str(self.home / "plafond.db")), patch.object(settings, "MAX_SESSION_AGENT_CALLS", 9), \
                patch.dict(essai.os.environ, {essai.CEILING: json.dumps(dict(tokens=300_000, appels=4))}):
            run = essai.bounded(execute)
            self.assertEqual((essai.consumed(), run("claude", "x", "implement")), ((0, 0), "answered"))
            call("claude", "implement", 60_000)
            call("codex", "research", 100_000)  # One call can pass its estimate.
            self.assertEqual((essai.consumed(), run("codex", "x", "research")), ((2, 160_000), "answered"))
            call("codex", "research", None)  # Stopped before its counters: it was maybe paid.
            self.assertEqual(essai.consumed(), (3, 235_000))
            with self.assertRaisesRegex(ValueError, "235000 tokens sur 300000.*70000. Aucun appel"):
                run("codex", "x", "research")
            self.assertEqual(run("claude", "x", "research"), "answered")
            call("claude", "research", 1000)
            with self.assertRaisesRegex(ValueError, "4 appels sur 4"):
                run("claude", "x", "research")
        self.assertEqual(made, ["implement", "research", "research"])

    def test_a_declared_total_counts_and_a_refused_call_hides_no_lost_one(self):
        with patch.object(store, "USAGE_DB", str(self.home / "plafond.db")), patch.object(settings, "MAX_SESSION_AGENT_CALLS", 9):
            store.store_usage("refused", "codex", "m", "research", 1, False, 1.0, dict(total_tokens=150_000))  # Its slot was given back.
            self.assertEqual(essai.consumed(), (1, 150_000))
            store.reserve_agent_calls("lost", ["codex"])
            self.assertEqual(essai.consumed(), (2, 225_000))
            # The same task, refused by the quota and then interrupted.
            store.store_usage("lost", "codex", "m", "research", 1, False, 1.0, dict(total_tokens=0), details=dict(released=True))
            self.assertEqual(essai.consumed(), (3, 225_000))

    def test_a_ceiling_of_zero_is_a_ceiling(self):
        for options, expected in ((["--tokens", "0", "--appels", "0"], dict(tokens=0, appels=0, semaine=None)), ([], dict(tokens=essai.TOKENS, appels=None, semaine=None))):
            seen = []
            with patch.object(essai, "isolate"), patch.dict(essai.os.environ), contextlib.redirect_stdout(io.StringIO()), \
                    patch.object(essai, "start", side_effect=lambda *_: seen.append(json.loads(essai.os.environ[essai.CEILING])) or 0):
                self.assertEqual(essai.main(["--dossier", str(self.home), *options, "lancer"]), 0)
            self.assertEqual(seen, [expected])

    def test_the_engine_that_the_trial_starts_has_the_same_ceiling(self):
        """The default command goes through this program, never straight to the engine. No provider is started here."""
        self.assertEqual(essai.CLI, ("-B", str(Path(essai.__file__).resolve()), "moteur"))
        def played(args):
            self.assertEqual(args, ["--policy", "p"])
            with self.assertRaisesRegex(ValueError, "Plafond de l'essai"):
                engine.execute("claude", "x", "implement")
            return 3
        with patch.object(store, "USAGE_DB", str(self.home / "vide.db")), patch.object(engine, "execute") as provider, \
                patch.object(cli, "main", side_effect=played), \
                patch.dict(essai.os.environ, {essai.CEILING: json.dumps(dict(tokens=1, appels=None))}):
            self.assertEqual(essai.engine_under_ceiling(["--policy", "p"]), 3)
        provider.assert_not_called()

    def test_the_stabilisation_stops_at_the_first_blocked_task(self):
        for first, expected in ((3, 1), (0, 2)):
            with patch.object(essai, "verify", return_value=0), patch.object(essai, "allow_calls", return_value=True), \
                    patch.object(routing.quota_sources, "read_codex", return_value=("account", [dict(minutes=10080, used=1)], ())), \
                    patch.object(essai, "launch", side_effect=[first, 0]) as launch, patch.object(essai, "unproven", return_value=[]), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(essai.stabilize(self.home), first)
            self.assertEqual(launch.call_count, expected)
        launch.assert_called_with(self.home, ["6"], ("orchestrator",), cut=True)

    def test_the_stabilisation_succeeds_only_when_its_four_tasks_are_proven(self):
        good = dict(fini=True, review="independent", coupure=True, controle=dict(visibles=True, caches=True, hors_perimetre=[]))
        failed_check = dict(good, controle=dict(good["controle"], caches=False))
        for lot, result, code in (("6", good, 0), ("1", failed_check, 3), ("6", dict(good, coupure=None), 3)):
            for each in essai.S3:
                essai.write(essai.paths(self.home, each, "orchestrator")[2], json.dumps(result if each == lot else good))
            with self.subTest(lot, code=code), patch.object(essai, "prepare"), patch.object(essai, "verify", return_value=0), \
                    patch.object(essai, "allow_calls", return_value=True), patch.object(essai, "weekly", return_value=1), \
                    patch.object(essai, "launch", return_value=0), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(essai.stabilize(self.home), code)

    def test_a_weekly_quota_that_was_reset_blocks_nothing(self):
        rows = [dict(minutes=10080, used=85, reset=essai.time.time() + shift) for shift in (-1, 60)]
        for kept, used in ((rows[:1], None), (rows[1:], 85)):
            with patch.object(routing.quota_state, "read", return_value=kept):
                self.assertEqual(essai.weekly("claude"), used)

    def test_the_stabilisation_needs_a_weekly_quota_below_80(self):
        for used, code in ((81, 3), (None, 3), (80, 0)):  # An unreadable quota is not a low one.
            rows = [dict(window="primary", minutes=300, used=99), dict(window="secondary", minutes=10080, used=used)]
            with patch.object(essai, "verify", return_value=0), patch.object(essai, "allow_calls", return_value=True), \
                    patch.object(routing.quota_sources, "read_codex", return_value=("account", rows, ())), \
                    patch.object(essai, "launch", return_value=0) as launch, patch.object(essai, "unproven", return_value=[]), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual((essai.stabilize(self.home), launch.called), (code, code == 0))
                launch.reset_mock()  # The owner can raise the limit, never hide an unreadable quota.
                self.assertEqual(essai.stabilize(self.home, 100), 3 if used is None else 0)

    def test_the_weekly_quota_is_read_again_before_each_call(self):
        limits = dict(tokens=10**6, appels=16, semaine=80)
        for agent, used, passes in (("codex", 80, True), ("codex", 81, False), ("codex", None, False),
                                    ("claude", 80, True), ("claude", 81, False), ("claude", None, True)):  # Claude says nothing before its first call.
            rows = [dict(minutes=300, used=99), dict(minutes=10080, used=used)]
            with self.subTest(agent, used=used), patch.object(essai, "consumed", return_value=(0, 0)), \
                    patch.object(routing.quota_sources, "read_codex", return_value=("account", rows, ())), \
                    patch.object(routing.quota_state, "read", return_value=rows), \
                    patch.dict(essai.os.environ, {essai.CEILING: json.dumps(limits)}):
                run = essai.bounded(lambda *args: "answered")
                if passes:
                    self.assertEqual(run(agent, "x", "implement"), "answered")
                else:
                    with self.assertRaisesRegex(ValueError, "quota hebdomadaire de " + agent + ".*Aucun appel"):
                        run(agent, "x", "implement")

    def test_a_method_that_nobody_runs_is_not_the_requested_test(self):
        repo = essai.paths(self.home, "4", "orchestrator")[0]
        essai.write(repo / "texte.py", SOLUTIONS["texte.py"])
        visible = repo / TESTS["4"][0]
        first = visible.read_text(encoding="utf-8")
        for name, accepted in (("verifier_test_suite", False), ("test_suite", True)):
            essai.write(visible, first + TESTS["4"][1].replace("test_suite", name))
            self.assertEqual(essai.judge(self.home, "4", "orchestrator")["caches"], accepted)

    def test_no_rule_of_a_lot_forbids_what_it_asks(self):
        for lot, spec in essai.LOTS.items():
            if spec.get("autres"):
                self.assertIn("sauf ceux que la demande nomme", (essai.paths(self.home, lot, "orchestrator")[0] / "AGENTS.md").read_text(encoding="utf-8"))

    def test_a_silent_agent_is_shown_during_a_trial(self):
        script = self.home / "silence.py"
        essai.write(script, "print('agent-orchestrator: codex has sent nothing for 60 s')\nprint('other')\n")
        with patch.object(essai, "CLI", ("-B", str(script))), contextlib.redirect_stdout(io.StringIO()) as out:
            essai.run_orchestrator(self.home, "1", {})
        self.assertIn("codex has sent nothing", out.getvalue())
        self.assertNotIn("other", out.getvalue())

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
        asked.assert_not_called()

    def test_planted_defect_is_reported_only_when_the_reviewer_finds_it(self):
        for strict, code, light in ((True, 0, True), (False, 3, False)):
            seen = []

            def reviewer(agent, prompt, mode, cwd, timeout, profile, task_id, *args, **kwargs):
                self.assertEqual(mode, "research")  # The planted developer never reaches a provider, and is no call of the trial.
                self.assertEqual(essai.consumed()[0], len(seen))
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
from fixtures import NO_CREDITS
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
