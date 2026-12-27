"""The trial must start broken, be solvable, and never launch a provider without a person."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import essai_reel as essai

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
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve() / "essai réel"
        with contextlib.redirect_stdout(io.StringIO()):
            essai.prepare(self.home, None)

    def test_each_lot_starts_broken_and_can_be_solved(self):
        for lot, spec in essai.LOTS.items():
            with self.subTest(lot):
                before = essai.judge(self.home, lot, "claude")
                self.assertEqual((before["visibles"], before["caches"]), (False, False))
                repo = essai.paths(self.home, lot, "claude")[0]
                for name in spec["fichiers"]:
                    essai.write(repo / name, SOLUTIONS[name])
                self.assertEqual(essai.judge(self.home, lot, "claude"),
                                 dict(visibles=True, caches=True, hors_perimetre=[], detail=[]))
                essai.write(repo / "autre.py", "")
                self.assertEqual(essai.judge(self.home, lot, "claude")["hors_perimetre"], ["autre.py"])

    def test_restart_archives_only_the_requested_lot(self):
        for lot in "12":
            essai.write(essai.paths(self.home, lot, "claude")[2], "{}")
        with contextlib.redirect_stdout(io.StringIO()):
            essai.prepare(self.home, "1")
        self.assertFalse(essai.paths(self.home, "1", "claude")[2].exists())
        self.assertTrue(essai.paths(self.home, "2", "claude")[2].exists())
        self.assertEqual(len(list((self.home / "archives").iterdir())), 2)

    def test_launch_needs_a_person_at_a_terminal(self):
        with patch.object(essai, "isolate") as isolate, patch.object(essai.sys, "stdin") as stdin, \
                contextlib.redirect_stdout(io.StringIO()), patch.dict(essai.os.environ):
            essai.os.environ.pop("ORCHESTRATOR_CHILD", None)
            for terminal, agent, answer in ((False, "", "OUI"), (True, "1", "OUI"), (True, "", "oui")):
                stdin.isatty.return_value = terminal
                essai.os.environ["CLAUDECODE"] = agent
                with patch("builtins.input", return_value=answer):
                    self.assertEqual(essai.launch(self.home, ["1"], ("claude",)), 3)
            isolate.assert_not_called()

    def test_cached_claude_input_is_counted(self):
        path = essai.paths(self.home, "1", "claude")[2]
        essai.write(path, json.dumps(dict(fini=True, secondes=1, controle=dict(caches=True, hors_perimetre=[]),
            calls=[dict(agent="claude", input_tokens=5, output_tokens=7, cached_input_tokens=100)])))
        with contextlib.redirect_stdout(io.StringIO()) as out:
            essai.summary(self.home)
        self.assertIn("| 112 | 0 |", out.getvalue())


if __name__ == "__main__":
    unittest.main()
