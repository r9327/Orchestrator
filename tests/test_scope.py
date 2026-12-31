"""Which files a request may change, and what the command says when it is not clear."""
import json
import os
from pathlib import Path
from unittest.mock import patch

from fixtures import PerimeterCase
from src import controller as c, engine, process, search, validation, workspace


class Scope(PerimeterCase):
    """One approved profile for several objectives, with an exact reason and next step."""

    def test_two_objectives_share_one_profile(self):
        for name in ("src/a.py", "src/deep/../b.py", "src/b.py"):
            self.target = name.replace("deep/../", "")
            code, out, err = self.cli("Corrige l'erreur de `%s:12`." % name)
            if ".." in name:
                self.assertEqual((code, len(self.asked)), (3, 1))
                self.assertIn("Outside the approved perimeter: src/deep/../b.py", err["reason"])
            else:
                self.assertEqual((code, out[0]["paths"]), (0, [name]), err)

    def test_edit_outside_the_named_file_is_refused(self):
        self.target = "src/other.py"
        code, _, err = self.cli("Fix src/a.py")
        self.assertEqual(code, 3)
        self.assertIn("Scope changed", err["reason"])

    def test_refusals_say_what_to_change_and_start_nothing(self):
        for prompt, changes, reason in (
                ("Fix src/a.py and lib/b.py", {}, "Outside the approved perimeter: lib/b.py"),
                ("Fix src/a.py", dict(batches=["src/a.py", "docs/x.md"]), "docs/x.md"),
                ("Fix src/.env.local", {}, "Protected"),
                ("Fix src/a.py", dict(perimeter=["*"]), "without wildcards"),
                ("Fix src/a.py", dict(perimeter=["../x/"]), "without wildcards"),
                ("Fix src/a.py", dict(paths=["src/a.py"]), "replaces paths")):
            with self.subTest(reason):
                code, _, err = self.cli(prompt, **changes)
                self.assertEqual(code, 3)
                self.assertIn(reason, err["reason"])
                self.assertNotIn("resume", err)
        self.assertEqual((self.asked, self.calls), ([], []))

    def test_addresses_and_context_words_are_not_paths(self):
        found = workspace.scope_paths(self.policy, "See https://site.org/src/z.py and HTTP/1 in src: update setup.cfg, v1.2")
        self.assertEqual(found, ["setup.cfg"])

    def test_the_launch_applies_the_perimeter_too(self):
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(self.policy)
        with self.assertRaisesRegex(ValueError, "Outside the approved perimeter"):
            engine.implement("codex", "Fix lib/a.py", self.repo, None, "ticket", "chat",
                        acceptance_commands=self.policy["commands"])
        self.assertEqual(self.asked, [])

    def test_unavailable_audit_gives_phase_and_working_command(self):
        choose = c.routing.choose
        with patch.object(c.routing, "choose", side_effect=lambda *args, **kwargs: dict(
                choose(*args, **kwargs), **(dict(mode="blocked", lead=None) if kwargs["reviewing"] else {}))):
            code, _, err = self.cli("Fix src/a.py", "--repo", self.repo)
        self.assertEqual((code, err["phase"]), (3, "validated"))
        self.assertIn("Independent review required", err["reason"])
        self.assertIn(err["task"], err["resume"])
        self.assertIn("it''s a profile.json", err["resume"])
        self.assertNotIn("src/a.py", err["resume"])
        with patch.object(search, "locate", side_effect=AssertionError("the saved answer is the one that counts")):
            self.assertEqual(self.cli("Fix src/a.py", "--repo", self.repo, "--resume", err["task"])[0], 0)
        self.assertEqual(len(self.asked), 1)


class NaturalScope(PerimeterCase):
    """A request without a path works inside the approved perimeter, and nowhere else."""

    def test_request_without_a_path(self):
        code, out, err = self.cli("Corrige l'arrondi des prix")
        self.assertEqual((code, out[0]["paths"]), (0, ["setup.cfg", "src/"]), err)

    def test_a_precise_request_without_a_path_needs_two_calls(self):
        """The names used by the request locate it. The rights stay those of the perimeter."""
        self.sources(prices="def total_price(): pass", report="from src.prices import total_price", other="x = 1")
        self.target = "src/prices.py"
        for prompt, calls, located in (
                ("Corrige l'arrondi de total_price", 2, ["src/prices.py", "src/report.py"]),
                ("Corrige l'arrondi dans le module prices", 2, ["src/prices.py"]),
                ("Corrige l'arrondi des montants", 3, []),
                ("Rends le projet meilleur, sans rien casser", 3, [])):
            with self.subTest(prompt):
                (Path(self.repo).parent / "db").unlink(missing_ok=True)
                self.calls.clear()
                self.asked.clear()
                code, out, err = self.cli(prompt, criteria=["Amounts are rounded to two decimals"], commit=False)
                self.assertEqual((code, out[0]["located"], out[0]["budget_needed"]["minimum"]), (0, located, calls), err)
                self.assertEqual(out[0]["paths"], ["setup.cfg", "src/"])
                self.assertEqual((len(self.asked), out[-1]["status"]["calls_reserved"]), (1, calls))
                self.assertEqual(out[-1]["status"]["planning"], "inline" if calls == 2 else "separate")
                self.assertEqual(out[-1]["status"]["review"], "independent")
                process.git(self.repo, "reset", "-q", "--hard")

    def test_risk_or_missing_criteria_keep_the_plan(self):
        self.sources(prices="def total_price(): pass")
        located = search.locate(self.repo, ["src/"], "Corrige total_price")
        self.assertEqual(located, ["src/prices.py"])
        policy = dict(paths=["src/"], criteria=["done"])
        self.assertTrue(c.short_plan(policy, located))
        for change in (dict(complex=True), dict(planning="full"), dict(criteria=None), dict(publish={"url": "x"}),
                       dict(batches=["a", "b"])):
            self.assertFalse(c.short_plan(dict(policy, **change), located), change)

    def test_a_widely_used_name_is_not_a_narrow_request(self):
        self.sources(**{name: "total_price()" for name in ("one", "two", "three", "four")})
        self.assertEqual(search.locate(self.repo, ["src/"], "Corrige total_price"), [])
        self.assertEqual(search.locate(self.repo, ["src/one.py"], "Corrige total_price"), [])
        self.assertEqual(search.locate(self.repo, ["src/"], "Corrige `x)` et la main"), [])

    def test_nothing_is_widened(self):
        for target, reason in (("lib.py", "Scope changed"), ("src/.env.local", "Protected"),
                               ("srcs/a.py", "Scope changed")):
            with self.subTest(target):
                self.target = target
                (Path(self.repo).parent / "db").unlink(missing_ok=True)
                original = engine.execute.side_effect
                def fake(agent, prompt, mode, cwd, *args, **kwargs):
                    Path(cwd, "srcs").mkdir(exist_ok=True)
                    return original(agent, prompt, mode, cwd, *args, **kwargs)
                with patch.object(engine, "execute", side_effect=fake):
                    code, _, err = self.cli("Corrige l'arrondi des prix")
                self.assertEqual(code, 3)
                self.assertIn(reason, err["reason"])

    def test_rules_below_an_open_folder_are_sent(self):
        Path(self.repo, "src/deep").mkdir(parents=True)
        Path(self.repo, "src/deep/AGENTS.md").write_text("deep rule")
        Path(self.repo, "python.md").write_text("python rule")
        process.git(self.repo, "add", ".")
        policy = json.dumps(dict(paths=["src/"], scoped_rules={"src/*.py": "python.md", "docs/*": "missing.md"}))
        text = validation.context(self.repo, json.loads(policy))
        self.assertIn("deep rule", text)
        self.assertIn("python rule", text)
        # S2.2: once the files are known, the other rules are named instead of sent. None disappears.
        Path(self.repo, "src/a.py").write_text("x")
        Path(self.repo, "src/deep/b.txt").write_text("x")
        short = validation.context(self.repo, json.loads(policy), ["src/a.py"])
        self.assertIn("python rule", short)
        self.assertNotIn("deep rule", short)
        self.assertIn("src/deep/AGENTS.md", short.split("Mandatory rules")[1])
        short = validation.context(self.repo, json.loads(policy), ["src/deep/b.txt"])
        self.assertIn("deep rule", short)
        self.assertIn("python.md (for src/*.py)", short.split("Mandatory rules")[1])
        self.assertNotIn("Mandatory rules", validation.context(self.repo, dict(paths=["src/a.py"])))

    def test_the_reviewer_gets_the_rules_of_the_real_change(self):
        """The developer may leave the files that the request named: the audit then names the rules of the new ones."""
        Path(self.repo, "src/deep").mkdir(parents=True)
        Path(self.repo, "src/deep/AGENTS.md").write_text("deep rule")
        self.sources(prices="def total_price(): pass")
        self.target = "src/deep/new.py"
        code, out, err = self.cli("Corrige total_price", criteria=["done"])
        self.assertEqual(code, 0, err)
        self.assertIn("Mandatory rules", self.asked[0])
        self.assertNotIn("deep rule", self.asked[0])
        audit = json.loads(engine.execute.call_args_list[-1].args[1].split("\n", 1)[1])
        self.assertEqual(audit["rules"], ["src/deep/AGENTS.md"])  # Codex loads the root rules itself.
