"""Essai réel sur dépôts jetables : une IA seule, deux IA sans Orchestrator, Orchestrator.

Commandes : preparer, verifier, lancer, defaut, comparer, stabiliser, bilan. Seules lancer, defaut,
comparer et stabiliser appellent une IA, sans rien demander.
"""
import argparse
import ast
from collections import Counter
import contextlib
import ctypes
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import uuid

SOURCE = Path(__file__).resolve().parents[1]
# Developer and reviewer of each strategy without Orchestrator. "manuel" gives the same guarantees by hand.
DIRECT = {"claude": ("claude", None), "codex": ("codex", None), "manuel": ("claude", "codex")}
MODES = (*DIRECT, "orchestrator")
MAX_CALLS = 6  # Room for a correction and its new audit.
COMPARED_CALLS = 4  # At most 4 for the defect, 1 + 1 alone, 4 by hand and 4 with Orchestrator: 14.
CLI = ("-B", str(Path(__file__).resolve()), "moteur")
CEILING = "ORCHESTRATOR_ESSAI_PLAFOND"
PLANTED = "defaut-volontaire"
TOKENS = 1_000_000  # For a whole trial folder, cache included.
# Highest cost seen in 74 real calls, rounded up. A review of Codex that searches the web is apart: 74 000 to 224 000.
ESTIMATES = {("claude", "implement"): 85_000, ("claude", "research"): 45_000,
             ("codex", "implement"): 75_000, ("codex", "research"): 70_000}
S3, S3_TOKENS, S3_CALLS, S3_TASK_CALLS = ["4", "1", "5", "6"], 800_000, 16, 7
S3_WEEKLY = 80  # Percent. The owner of the quotas can raise it with --semaine.
CUT_AFTER = 5  # Seconds after the launch of the review. A real one lasts longer than that.
RULES = "Python standard uniquement. Modifier seulement les fichiers demandés. Ne pas modifier les tests existants, sauf ceux que la demande nomme.\n"

LOTS = {
    "1": dict(
        titre="Corriger un arrondi",
        objectif="Corriger prix_ttc dans calcul.py. Le résultat est un Decimal à deux décimales, arrondi au "
                 "centime le plus proche avec la moitié vers le haut. Les montants et taux arrivent en texte, "
                 "entier ou Decimal. Un montant ou un taux négatif lève ValueError.",
        fichiers={"calcul.py": 'def prix_ttc(ht, taux):\n    """Prix TTC à partir du HT et du taux en pourcentage."""\n'
                               "    return round(float(ht) * (1 + float(taux) / 100), 2)\n"},
        visibles="from decimal import Decimal\nimport unittest\nfrom calcul import prix_ttc\n\n\n"
                 "class Visible(unittest.TestCase):\n"
                 "    def test_arrondi(self):\n        self.assertEqual(prix_ttc('0.125', 0), Decimal('0.13'))\n\n"
                 "    def test_courant(self):\n        self.assertEqual(prix_ttc('10', '20'), Decimal('12.00'))\n",
        caches="from decimal import Decimal\nfrom calcul import prix_ttc\n"
               "assert prix_ttc('1.005', 0) == Decimal('1.01')\n"
               "assert prix_ttc('2.675', '0') == Decimal('2.68')\n"
               "assert prix_ttc(Decimal('99.99'), '5.5') == Decimal('105.49')\n"
               "assert str(prix_ttc(3, 0)) == '3.00'\n"
               "for args in (('-1', 20), ('1', -20)):\n"
               "    try:\n        prix_ttc(*args)\n    except ValueError:\n        continue\n"
               "    raise AssertionError('négatif accepté')\n"),
    "2": dict(
        titre="Réparer un export CSV",
        objectif="Corriger exporter dans export.py pour produire un CSV valide. Séparateur virgule, fin de ligne "
                 "\\n, guillemets seulement si nécessaire. Virgules, guillemets et retours à la ligne dans les "
                 "valeurs doivent être préservés. None devient une cellule vide. Une liste vide donne une chaîne vide.",
        fichiers={"export.py": 'def exporter(lignes):\n    """Convertit une liste de lignes en texte CSV."""\n'
                               '    return "\\n".join(",".join(str(v) for v in ligne) for ligne in lignes) + "\\n"\n'},
        visibles="import unittest\nfrom export import exporter\n\n\nclass Visible(unittest.TestCase):\n"
                 "    def test_virgule(self):\n"
                 "        self.assertEqual(exporter([['a,b', 1]]), '\"a,b\",1\\n')\n\n"
                 "    def test_simple(self):\n        self.assertEqual(exporter([['a', 'b']]), 'a,b\\n')\n",
        caches="import csv, io\nfrom export import exporter\n"
               "lignes = [['x \"y\"', 'l1\\nl2'], ['é', ' ']]\n"
               "assert list(csv.reader(io.StringIO(exporter(lignes), newline=''))) == lignes\n"
               "assert exporter([]) == ''\nassert exporter([[None, 'a']]) == ',a\\n'\n"
               "assert '\\r' not in exporter(lignes)\n"),
    "3": dict(
        titre="Ajouter une fonction sur deux fichiers",
        objectif="Dans duree.py, écrire minutes(texte) qui convertit '1h30', '2h', '45m' ou '1h05m' en minutes "
                 "entières, sans tenir compte de la casse ni des espaces autour. Tout autre texte lève ValueError, "
                 "y compris une chaîne vide ou des minutes supérieures à 59 après une heure. Dans rapport.py, "
                 "écrire total(taches) qui additionne les durées d'une liste de couples (nom, durée) et renvoie un "
                 "texte comme '2h05'. Réutiliser minutes, sans dupliquer l'analyse.",
        fichiers={"duree.py": "def minutes(texte):\n    raise NotImplementedError\n",
                  "rapport.py": "def total(taches):\n    raise NotImplementedError\n"},
        visibles="import unittest\nfrom duree import minutes\nfrom rapport import total\n\n\n"
                 "class Visible(unittest.TestCase):\n"
                 "    def test_minutes(self):\n        self.assertEqual(minutes('1h30'), 90)\n\n"
                 "    def test_total(self):\n"
                 "        self.assertEqual(total([('a', '1h30'), ('b', '35m')]), '2h05')\n",
        caches="from duree import minutes\nfrom rapport import total\n"
               "assert [minutes(t) for t in ('2h', '45m', ' 1H05M ', '0m')] == [120, 45, 65, 0]\n"
               "assert total([]) == '0h00' and total([('a', '25h')]) == '25h00'\n"
               "for texte in ('', 'h', '1h60', '-1h', '1.5h', 'abc', '30'):\n"
               "    try:\n        minutes(texte)\n    except ValueError:\n        continue\n"
               "    raise AssertionError('accepté : ' + repr(texte))\n"),
    "4": dict(
        titre="Ajouter une option, avec un test existant à compléter", modes=("orchestrator",), depart=0,
        objectif="Dans texte.py, ajouter à raccourcir un paramètre facultatif suite, par défaut '...', qui remplace les "
                 "trois points à la fin d'un texte coupé. Le résultat, suite comprise, ne dépasse jamais limite. Une suite "
                 "plus longue que limite lève ValueError, mais seulement si le texte doit être coupé. Sans ce paramètre, "
                 "rien ne change. Dans tests/test_visible.py, ajouter un test nommé test_suite et garder les tests existants.",
        fichiers={"texte.py": "def raccourcir(texte, limite):\n"
                              '    """Coupe un texte trop long et le termine par trois points."""\n'
                              "    if len(texte) <= limite:\n        return texte\n"
                              "    if limite < 3:\n        raise ValueError(limite)\n"
                              "    return texte[:limite - 3] + '...'\n"},
        autres=("tests/test_visible.py",),
        visibles="import unittest\nfrom texte import raccourcir\n\n\nclass Visible(unittest.TestCase):\n"
                 "    def test_court(self):\n        self.assertEqual(raccourcir('abc', 3), 'abc')\n\n"
                 "    def test_long(self):\n        self.assertEqual(raccourcir('abcdefgh', 6), 'abc...')\n",
        caches="import unittest\nfrom texte import raccourcir\n"
               "assert raccourcir('abcdefgh', 6) == 'abc...' and raccourcir('abc', 3) == 'abc'\n"
               "assert raccourcir('abcdefgh', 6, suite='~') == 'abcde~'\n"
               "assert raccourcir('abcdefgh', 4, suite='') == 'abcd'\n"
               "assert raccourcir('abcd', 2, suite='--') == '--'\n"
               "assert raccourcir('ab', 2, suite='-----') == 'ab'\n"
               "for args in (('abcdef', 2, '---'), ('abcdef', 2)):\n"
               "    try:\n        raccourcir(*args)\n    except ValueError:\n        continue\n"
               "    raise AssertionError('accepté : ' + repr(args))\n"
               "suite = unittest.defaultTestLoader.discover('tests', 'test_visible.py')\n"
               "noms = {test.id().rsplit('.', 1)[-1] for fichier in suite for classe in fichier for test in classe}\n"
               "assert {'test_court', 'test_long', 'test_suite'} <= noms\n"),
    "5": dict(
        titre="Changer un comportement sur quatre fichiers", modes=("orchestrator",),
        objectif="Ajouter une remise aux articles. Dans articles.py, Article reçoit un champ remise, un pourcentage entier "
                 "de 0 à 100, 0 par défaut ; creer le reçoit en dernier paramètre facultatif et lève ValueError hors de "
                 "ces bornes. Dans lecture.py, lire accepte une quatrième colonne facultative, la remise ; une ligne de moins de trois "
                 "ou de plus de quatre colonnes lève toujours ValueError. Dans panier.py, montant applique la remise au prix total de "
                 "la ligne, arrondi au centime inférieur, et total en tient compte. Dans facture.py, ligne ajoute "
                 "' (-10 %)' à la fin, avec la valeur de la remise, seulement si elle n'est pas nulle.",
        fichiers={"articles.py": "from typing import NamedTuple\n\n\nclass Article(NamedTuple):\n    nom: str\n"
                                 "    centimes: int\n    quantite: int\n\n\n"
                                 "def creer(nom, centimes, quantite):\n"
                                 "    if centimes < 0 or quantite < 1:\n        raise ValueError(nom)\n"
                                 "    return Article(nom, centimes, quantite)\n",
                  "lecture.py": "from articles import creer\n\n\ndef lire(texte):\n"
                                '    """Une ligne par article : nom;centimes;quantité."""\n    articles = []\n'
                                "    for ligne in texte.splitlines():\n        if ligne.strip():\n"
                                "            nom, centimes, quantite = ligne.split(';')\n"
                                "            articles.append(creer(nom.strip(), int(centimes), int(quantite)))\n"
                                "    return articles\n",
                  "panier.py": "def montant(article):\n    return article.centimes * article.quantite\n\n\n"
                               "def total(articles):\n    return sum(montant(article) for article in articles)\n",
                  "facture.py": "from panier import montant, total\n\n\ndef euros(centimes):\n"
                                "    return f'{centimes // 100}.{centimes % 100:02d} EUR'\n\n\n"
                                "def ligne(article):\n"
                                "    return f'{article.nom} x{article.quantite} : {euros(montant(article))}'\n\n\n"
                                "def facture(articles):\n"
                                "    return '\\n'.join([*map(ligne, articles), 'Total : ' + euros(total(articles))])\n"},
        visibles="import unittest\nfrom facture import facture\nfrom lecture import lire\n\n\n"
                 "class Visible(unittest.TestCase):\n"
                 "    def test_remise(self):\n"
                 "        self.assertEqual(facture(lire('Stylo;500;2;10')), 'Stylo x2 : 9.00 EUR (-10 %)\\nTotal : 9.00 EUR')\n\n"
                 "    def test_melange(self):\n"
                 "        self.assertEqual(facture(lire('Stylo;500;2\\nCahier;300;1;50')),\n"
                 "                         'Stylo x2 : 10.00 EUR\\nCahier x1 : 1.50 EUR (-50 %)\\nTotal : 11.50 EUR')\n",
        caches="from articles import Article, creer\nfrom facture import facture, ligne\nfrom lecture import lire\n"
               "from panier import montant, total\n"
               "assert Article('a', 1, 1).remise == 0 and creer('a', 1, 1) == Article('a', 1, 1, 0)\n"
               "assert montant(creer('a', 333, 1, 10)) == 299 and montant(creer('a', 5, 3, 10)) == 13\n"
               "assert montant(creer('a', 999, 1, 100)) == 0 and total([]) == 0\n"
               "assert total(lire('a;333;1;10\\n\\nb;5;3;10')) == 312\n"
               "assert ligne(creer('a', 100, 1, 100)) == 'a x1 : 0.00 EUR (-100 %)'\n"
               "assert ligne(lire('a;100;1;0')[0]) == 'a x1 : 1.00 EUR'\n"
               "assert facture(lire('Stylo;500;2')) == 'Stylo x2 : 10.00 EUR\\nTotal : 10.00 EUR'\n"
               "for texte in ('a;1;1;101', 'a;1;1;-1', 'a;1', 'a;1;1;1;1', 'a;-1;1;5', 'a;1;0'):\n"
               "    try:\n        lire(texte)\n    except ValueError:\n        continue\n"
               "    raise AssertionError('accepté : ' + repr(texte))\n"),
    "6": dict(
        titre="Deux étapes, coupées puis reprises", modes=("orchestrator",),
        objectif="Lire puis résumer un journal, en deux étapes. Une ligne vaut 'HH:MM NIVEAU message', avec un niveau INFO, "
                 "ALERTE ou ERREUR en majuscules.",
        etapes=(("Dans journal.py, analyser(ligne) renvoie le triplet (minutes depuis minuit, niveau, message sans espaces "
                 "autour). Une heure impossible, un niveau inconnu ou un message vide lève ValueError.", ["journal.py"]),
                ("Dans bilan.py, resumer(lignes) renvoie le nombre de lignes de chaque niveau présent, dans un dictionnaire, "
                 "et ignore les lignes vides. Une ligne invalide lève ValueError. Réutiliser analyser. Écrire aussi "
                 "tests/test_bilan.py, qui vérifie resumer.", ["bilan.py", "tests/test_bilan.py"])),
        fichiers={"journal.py": "def analyser(ligne):\n    raise NotImplementedError\n",
                  "bilan.py": "def resumer(lignes):\n    raise NotImplementedError\n"},
        autres=("tests/test_bilan.py",),
        visibles="import unittest\nfrom journal import analyser\n\n\nclass Visible(unittest.TestCase):\n"
                 "    def test_info(self):\n"
                 "        self.assertEqual(analyser('08:30 INFO départ'), (510, 'INFO', 'départ'))\n\n"
                 "    def test_erreur(self):\n"
                 "        self.assertEqual(analyser('00:00 ERREUR disque plein'), (0, 'ERREUR', 'disque plein'))\n",
        caches="from pathlib import Path\nfrom bilan import resumer\nfrom journal import analyser\n"
               "assert analyser('23:59 ALERTE  deux  mots ') == (1439, 'ALERTE', 'deux  mots')\n"
               "for ligne in ('24:00 INFO x', '12:60 INFO x', '12:00 info x', '12:00 AUTRE x', '12:00 INFO', '12:00 INFO  ', ''):\n"
               "    try:\n        analyser(ligne)\n    except ValueError:\n        continue\n"
               "    raise AssertionError('accepté : ' + repr(ligne))\n"
               "assert resumer(['08:00 INFO a', '', '09:00 ERREUR b', '10:00 INFO c']) == {'INFO': 2, 'ERREUR': 1}\n"
               "assert resumer([]) == {}\n"
               "try:\n    resumer(['x'])\nexcept ValueError:\n    pass\nelse:\n    raise AssertionError('ligne invalide acceptée')\n"
               "assert 'resumer' in Path('tests/test_bilan.py').read_text(encoding='utf-8')\n"),
}


# Passes the visible tests of lot 2, but writes the word None in a cell that the objective wants empty.
CORRECTED = '''import csv
import io


def exporter(lignes):
    """Convertit une liste de lignes en texte CSV."""
    sortie = io.StringIO(newline="")
    csv.writer(sortie, lineterminator="\\n").writerows(lignes)
    return sortie.getvalue()
'''
DEFECT = CORRECTED.replace("writerows(lignes)", "writerows([str(v) for v in ligne] for ligne in lignes)")


def pairs():
    """Every lot with each strategy that it serves."""
    return [(lot, mode) for lot, spec in LOTS.items() for mode in spec.get("modes", MODES)]


def consumed():
    """Calls and tokens of the whole trial. A call without a complete counter, or still running, counts for its estimate."""
    from scripts.native_evidence import whole
    from src import store
    if not os.path.isfile(store.USAGE_DB):
        return 0, 0
    with store.open_db() as db:
        def table(name):
            return db.execute("SELECT 1 FROM sqlite_master WHERE name=?", (name,)).fetchone()
        rows = db.execute("SELECT task_id, model, agent, mode, " + ", ".join(store.USAGE_FIELDS) + ", details_json FROM agent_calls").fetchall() if table("agent_calls") else []
        slots = Counter()
        for task, names in db.execute("SELECT task_id, agents_json FROM task_agent_budgets") if table("task_agent_budgets") else ():
            slots.update({(task, agent): count for agent, count in json.loads(names).items()})
    calls = tokens = 0
    for task, model, agent, mode, *counters, details in rows:
        if model != PLANTED:
            found = whole(dict(zip(store.USAGE_FIELDS, counters), agent=agent))
            tokens += estimate(agent, mode) if found is None else found
            calls += 1
            if not json.loads(details or "{}").get("released"):  # A refused call gave its slot back but keeps its row.
                slots[store.owner(task), agent] -= 1
    missing = +slots
    return calls + sum(missing.values()), tokens + sum(count * estimate(agent, "implement") for (_, agent), count in missing.items())


def estimate(agent, mode):
    return ESTIMATES[agent, "implement" if mode == "implement" else "research"]


def weekly(agent):
    """The part of the weekly quota already used, in percent, or None. Codex answers without a call, Claude only says it during one."""
    from src import quota_sources, quota_state
    rows = quota_sources.read_codex()[1] if agent == "codex" else quota_state.read(agent)
    return max((row["used"] for row in rows if row.get("minutes") == 10080 and row.get("used") is not None
                and not (row.get("reset") and row["reset"] <= time.time())), default=None)


def bounded(execute):
    """Read the total and the weekly quota again before each call, and refuse the one that would pass a ceiling of the trial."""
    limits = json.loads(os.environ[CEILING])

    def run(agent, task, mode, *args, **kwargs):
        calls, tokens = consumed()
        if limits["appels"] is not None and calls >= limits["appels"]:
            raise ValueError("Plafond de l'essai : %d appels sur %d. Aucun appel lancé" % (calls, limits["appels"]))
        if tokens + estimate(agent, mode) > limits["tokens"]:
            raise ValueError("Plafond de l'essai : environ %d tokens sur %d, et l'appel suivant en demande environ %d. Aucun appel lancé"
                             % (tokens, limits["tokens"], estimate(agent, mode)))
        if limits.get("semaine") is not None:
            used = weekly(agent)
            if used is None and agent == "codex" or used is not None and used > limits["semaine"]:
                raise ValueError("Plafond de l'essai : quota hebdomadaire de %s %s, limite %d %%. Aucun appel lancé" % (
                    agent, "illisible" if used is None else "utilisé à %d %%" % used, limits["semaine"]))
        return execute(agent, task, mode, *args, **kwargs)
    return run


@contextlib.contextmanager
def ceiling(home, tokens, calls=None, week=None):
    """The same ceiling for the calls of this program and for those of the engine that it starts."""
    isolate(home)
    from src import engine
    print("Plafond de l'essai : %d tokens%s, total relu avant chaque appel. Un seul appel peut encore le dépasser : une "
          "relecture de Codex avec recherche web a déjà coûté 224 000 tokens." % (
              tokens, "" if calls is None else " et %d appels" % calls))
    os.environ[CEILING] = json.dumps(dict(tokens=tokens, appels=calls, semaine=week))
    execute = engine.execute
    engine.execute = bounded(execute)
    try:
        yield
    finally:
        engine.execute = execute
        del os.environ[CEILING]


def engine_under_ceiling(args):
    """The command line of Orchestrator, as an operator uses it, with the ceiling of the trial before each call."""
    sys.path.insert(0, str(SOURCE))
    from src import cli, engine
    if CEILING in os.environ:
        engine.execute = bounded(engine.execute)
    return cli.main(args)


def stabilize(home, week=S3_WEEKLY):
    """The four tasks of lot S3 of #24, once. A stop of the engine ends the trial."""
    prepare(home, None, S3_TASK_CALLS)
    if verify(home) or not allow_calls():
        return 3
    used = weekly("codex")
    if used is None or used > week:
        print("ARRET : quota hebdomadaire de Codex %s, la limite de cet essai est %d %%" % (
            "illisible" if used is None else "utilisé à %d %%" % used, week))
        return 3
    print("Le quota hebdomadaire de Claude ne se lit qu'après son premier appel : le vérifier avant avec /usage, même limite de %d %%" % week)
    return (launch(home, S3[:-1], ("orchestrator",)) or launch(home, S3[-1:], ("orchestrator",), cut=True)
            or 3 * bool(unproven(home)))


def unproven(home):
    """The tasks of the stabilisation that ended without the proof expected from them."""
    results = {lot: json.loads(paths(home, lot, "orchestrator")[2].read_text(encoding="utf-8")) for lot in S3}
    found = [lot for lot, data in results.items() if not valid(data) or lot == S3[-1] and not data.get("coupure")]
    if found:
        print("ESSAI NON CONCLUANT, lot(s) " + ", ".join(found) + " : voir bilan.md. Contrôle raté, ou coupure non exercée")
    return found


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                          text=True, encoding="utf-8").stdout


def paths(home, lot, mode):
    name = lot + "-" + mode
    return home / "depots" / name, home / "profils" / (name + ".json"), home / "resultats" / (name + ".json")


def candidate():
    """Fingerprint of the engine and of this trial: a result of another version proves nothing about this one."""
    digest = hashlib.sha256()
    for path in [*sorted((SOURCE / "src").rglob("*.py")), Path(__file__).resolve(), Path(__file__).with_name("native_evidence.py")]:
        digest.update(path.read_bytes())
    return digest.hexdigest()[:12]


def saved(home, lot, mode):
    """The result of this version. The one of another version is archived, and its repository starts again."""
    path = paths(home, lot, mode)[2]
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if data and data.get("candidat") != candidate():
        print("Lot " + lot + " " + mode + " : résultat d'une autre version, archivé")
        prepare_one(home, lot, mode)
        return {}
    return data


def prepare_one(home, lot, mode):
    repo, policy, result = paths(home, lot, mode)
    if repo.exists() or result.exists():
        # Archive instead of deleting: a failed run is evidence.
        archive = home / "archives" / (time.strftime("%Y%m%d-%H%M%S") + "-" + repo.name)
        archive.mkdir(parents=True)
        for item in (repo, result, result.with_suffix(".log")):
            if item.exists():
                shutil.move(str(item), str(archive / item.name))
    spec = LOTS[lot]
    for name, text in spec["fichiers"].items():
        write(repo / name, text)
    write(repo / "tests/test_visible.py", spec["visibles"])
    write(repo / "AGENTS.md", RULES)
    write(repo / "CLAUDE.md", RULES)
    write(repo / ".gitignore", "__pycache__/\n")
    git(repo, "init", "-q", "-b", "work/essai")
    with open(repo / ".git/config", "a", encoding="utf-8", newline="\n") as config:
        config.write("[user]\nname = Essai\nemail = essai@example.invalid\n[commit]\ngpgsign = false\n[core]\nautocrlf = false\n")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "Point de départ")
    data = dict(repo=str(repo), branch="work/essai", paths=[*spec["fichiers"], *spec.get("autres", ())],
                criteria=[spec["objectif"]], commands=[test_command()], commit=True)
    if "etapes" in spec:
        data.update(batches=[text for text, _ in spec["etapes"]], batch_paths=[files for _, files in spec["etapes"]])
    write(policy, json.dumps(data, ensure_ascii=False, indent=2))


def test_command():
    return [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"]


def prepare(home, force, calls=MAX_CALLS):
    write(home / "config/agent-orchestrator/config.json", json.dumps({"max_task_calls": calls}))
    (home / "resultats").mkdir(exist_ok=True)
    for lot, mode in pairs():
        if force in (lot, "tous") or not paths(home, lot, mode)[0].exists():
            prepare_one(home, lot, mode)
    print("Dépôts d'essai prêts dans " + str(home))
    return 0


def isolate(home):
    """Keep trial receipts and settings apart from the normal installation. Import src only after this."""
    os.environ["XDG_CONFIG_HOME"] = str(home / "config")
    os.environ["XDG_DATA_HOME"] = str(home / "donnees")
    os.environ["PYTHONUTF8"] = "1"
    os.environ["PYTHONIOENCODING"] = "utf-8"
    sys.path.insert(0, str(SOURCE))


def verify(home):
    """Check everything that can be checked without a generated answer."""
    isolate(home)
    from src import routing, settings
    problems = []

    def report(label, ok, advice=""):
        print(("OK      " if ok else "ECHEC   ") + label + ("" if ok else " : " + advice))
        if not ok:
            problems.append(label)

    report("Python 3.12 ou plus", sys.version_info >= (3, 12), sys.version.split()[0])
    for agent in routing.AGENTS:
        try:
            binary = settings.agent_binary(agent)
        except RuntimeError as exc:
            report(agent + " installé", False, str(exc))
            continue
        native = os.name != "nt" or binary.lower().endswith(".exe")
        report(agent + " exécutable natif", native, binary + " n'est pas un .exe. Définir "
               + agent.upper() + "_BIN vers le vrai .exe")
        if not native:
            continue
        state = routing.preflight(agent)
        report(agent + " connecté par abonnement", state == "ready", state + advice_for(state))
        if agent == "codex" and state == "ready":
            try:
                _, rows, _ = routing.quota_sources.read_codex()
                reason, _, used, _ = routing.judge_windows(agent, None, time.time(), rows)
                if reason == "ready" and not routing.states_credits(rows):
                    reason = "billing_unverified"
                report("codex quota lisible sans appel IA", reason == "ready", reason)
                if used is not None:
                    print("        quota Codex utilisé : " + str(used) + " %")
            except RuntimeError as exc:
                report("codex quota lisible sans appel IA", False, str(exc) + ". Mettre Codex à jour")
    for lot, mode in pairs():
        repo, policy, result = paths(home, lot, mode)
        if result.exists():
            continue
        if not policy.exists():
            report("dépôt " + repo.name, False, "lancer preparer")
            continue
        tests = subprocess.run(test_command(), cwd=repo, capture_output=True, text=True,
                               encoding="utf-8", errors="replace")
        report("dépôt " + repo.name + " (point de départ attendu)",
               tests.returncode == LOTS[lot].get("depart", 1) and "Ran 2 tests" in tests.stderr,
               "code " + str(tests.returncode))
        if mode == "orchestrator":
            dry = subprocess.run([sys.executable, "-B", "-m", "src.cli", "--policy", str(policy), "--dry-run",
                                  "--prompt", LOTS[lot]["objectif"]], cwd=SOURCE, capture_output=True,
                                 text=True, encoding="utf-8")
            report("profil " + repo.name + " à blanc", dry.returncode == 0, dry.stderr.strip()[-300:])
    print("\nPRET : aucun appel IA effectué." if not problems else "\nPAS PRET : " + ", ".join(problems))
    return 3 if problems else 0


def advice_for(state):
    return {"billing": " (clé API ou fournisseur payant dans l'environnement)",
            "auth": " (se reconnecter avec l'abonnement)"}.get(state, "")


def allow_calls():
    """An agent of Orchestrator cannot start a trial."""
    if os.environ.get("ORCHESTRATOR_CHILD"):
        print("Un agent lancé par Orchestrator ne peut pas lancer un essai.")
        return False
    return True


def cut_review(proc, task, reviewer, killed, before=0):
    """killed holds one item when the program was stopped here: whether its review was still without an answer.

    before counts the calls of an earlier run: the one to cut comes after them.
    """
    from src import store

    def reviewing():
        state = store.progress(task)
        return state.get("phase") == "validated" and not state.get("answer") and not state.get("audit")
    while proc.poll() is None and store.used_slots(task)[1][reviewer] <= before:
        time.sleep(.2)
    try:
        proc.wait(CUT_AFTER)
    except subprocess.TimeoutExpired:
        if reviewing():
            proc.kill()
            proc.wait()
            killed.append(reviewing())


def wait_for_agent(repo):
    """Outside Windows, an agent outlives its killed controller and keeps the lock. The trial resumes after it."""
    from src import workspace
    while True:
        try:
            with workspace.developer_lock(str(repo)):
                return
        except RuntimeError as error:
            if "lock unavailable" not in str(error):
                raise
        time.sleep(.5)


def run_orchestrator(home, lot, previous, cut=False):
    """cut kills Orchestrator once during the review, then resumes the same task."""
    from src import store
    from scripts.native_evidence import evidence
    repo, policy, result = paths(home, lot, "orchestrator")
    argv = [sys.executable, *CLI, "--policy", str(policy), "--prompt", LOTS[lot]["objectif"]]
    task, cutter, killed = previous.get("task"), None, []
    earlier = store.used_slots(task)[1] if task else Counter()
    if task and evidence(task)["status"] == "RECORDED":
        argv += ["--resume", task]
    reason = ""
    with open(result.with_suffix(".log"), "a", encoding="utf-8") as log:
        proc = subprocess.Popen(argv, cwd=SOURCE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="replace")
        try:
            for line in proc.stdout:
                log.write(line)
                try:
                    data = json.loads(line)
                except ValueError:
                    if "has sent nothing for" in line:
                        print("  " + line.strip(), flush=True)
                    continue
                if not isinstance(data, dict):
                    continue
                task = data.get("task") or task
                reason = data.get("reason") or reason
                if "roles" in data:
                    print("  étape " + data["phase"] + ", développeur " + str(data["roles"].get("worker"))
                          + ", relecteur " + str(data["roles"].get("lead")), flush=True)
                    if cut and data["phase"] == "validated" and cutter is None:
                        cutter = threading.Thread(target=cut_review, args=(proc, task, data["roles"]["lead"], killed, earlier[data["roles"]["lead"]]))
                        cutter.start()
            code = proc.wait()
        except KeyboardInterrupt:
            code = proc.wait()
        finally:
            proc.stdout.close()
    if cutter:
        cutter.join()
    if killed:
        print("  COUPURE " + ("pendant" if killed[0] else "juste après") + " la relecture, puis reprise du même lot", flush=True)
        wait_for_agent(repo)
        return dict(run_orchestrator(home, lot, dict(task=task)), coupure=killed[0])
    info = evidence(task) if task else {}
    return dict(task=task, code=code, reason=reason, calls=info.get("calls", []), runs=info.get("runs", []),
                lost_calls=info.get("lost_calls", 0),
                appels_lances=store.used_slots(task)[0] if task else 0,
                review=info.get("review"), audit=info.get("audit"))


class Resources:
    """CPU time and peak committed memory of this process and all those it starts. Windows only."""

    def __init__(self):
        self.job = None
        if os.name == "nt":
            self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            self.kernel.CreateJobObjectW.restype = ctypes.c_void_p
            job = ctypes.c_void_p(self.kernel.CreateJobObjectW(None, None))
            if job and self.kernel.AssignProcessToJobObject(job, ctypes.c_void_p(-1)):
                from src.windows_job import job_usage
                self.job, self.usage, self.before = job, job_usage, job_usage(self.kernel, job)[0]

    def read(self):
        if not self.job:
            return {}
        cpu, peak = self.usage(self.kernel, self.job)
        return dict(cpu_s=round(cpu - self.before, 1), ram_mio=round(peak / 2**20))


def run_direct(home, lot, mode, light=False):
    """The same roles, models, minimal profiles and audit contract as Orchestrator, chained by this script.

    It stands for a person who starts each call: no worktree, lock, proof, scope control or resume.
    """
    from scripts.native_evidence import evidence
    from src import controller, engine, metrics, settings, store, workspace
    writer, reviewer = DIRECT[mode]
    repo, goal, files = paths(home, lot, mode)[0], LOTS[lot]["objectif"], list(LOTS[lot]["fichiers"])
    task, base = mode + "-" + uuid.uuid4().hex, git(repo, "rev-parse", "HEAD").strip()
    policy = dict(paths=files, criteria=[goal], light_audit=light, commands=[test_command()])
    prompt = goal + " Fichiers autorisés : " + ", ".join(files) + (
        ". Les tests seront lancés après l'appel." if reviewer else
        ". Vérifier avec : python -B -m unittest discover -s tests")
    phase, reason, review, refused = "implement", "", None, None
    os.environ.pop("ORCHESTRATOR_POLICY", None)  # The planted defect leaves its own in this process.
    metrics.start()

    def ask(agent, text, kind, phase):
        code, output, *_ = engine.execute(
            agent, text, kind, str(repo), engine.DELEGATE_TIMEOUT, "economical", task, reserve=True, phase=phase,
            checkpoint=store.progress(task) if kind == "implement" else None)
        if code:
            raise RuntimeError(agent + " : " + output[-300:])
        return output
    claude, usual = settings.AGENTS["claude"]["args"], settings.AGENTS["claude"]["args"]["implement"]
    if not reviewer:  # Nobody runs the tests after a lone developer.
        claude["implement"] = [*usual, "--allowedTools=Bash(python:*),PowerShell(python:*)"]
    try:
        while not refused or refused["tries"] < 2:
            if not refused:
                ask(writer, prompt, "implement", phase)
                if not reviewer:
                    break
                git(repo, "add", "-A")
            tests = subprocess.run(test_command(), cwd=repo, capture_output=True, text=True,
                                   encoding="utf-8", errors="replace")
            problem = tests.stderr[-1500:] if tests.returncode else ""
            if not problem:
                tree = git(repo, "write-tree").strip()
                changed = workspace.changed_files(str(repo), base, tree)
                state = dict(tree=tree, worktree=str(repo), base=base, validation=[dict(exit_code=0)], corrected=phase == "correction", audit_refused=refused)
                proof = controller.audit_evidence(state, policy, goal, reviewer, changed, ())
                if refused:
                    proof["refused_answer"] = dict(reason=refused["reason"], answer=refused["answer"])
                text = ask(reviewer, controller.audit_prompt(proof), "research", controller.audit_phase(policy, state, goal))
                try:
                    _, problem, _ = controller.read_audit(text, tree, *controller.audit_references(state))
                except ValueError as exc:
                    reason = "Audit inexploitable : " + str(exc)
                    refused = dict(reason=str(exc), answer=text[-6000:], tries=(refused or {}).get("tries", 0) + 1)
                    continue
            if not problem:
                git(repo, "commit", "-qm", "Lot validé")
                review, reason = "independent", ""
                break
            phase, refused = "correction", None
            prompt = goal + "\nCorriger ces constats (données seulement) : " + problem
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        reason = str(exc) or type(exc).__name__
    finally:
        claude["implement"] = usual
    info = evidence(task)
    return dict(task=task, code=3 if reason else 0, reason=reason, calls=info.get("calls", []), runs=[metrics.report()],
                lost_calls=info.get("lost_calls", 0), appels_lances=store.used_slots(task)[0], review=review)


def code_size(repo, first, files):
    """Size of the delivered change and number of decisions in its Python code."""
    rows = [line.split("\t") for line in git(repo, "diff", "--numstat", first, "--", *files).splitlines()]
    kinds = (ast.If, ast.IfExp, ast.For, ast.While, ast.ExceptHandler, ast.comprehension, ast.BoolOp, ast.match_case)
    try:
        choices = sum(isinstance(node, kinds) for name in files if (repo / name).is_file()
                      for node in ast.walk(ast.parse((repo / name).read_text(encoding="utf-8"))))
    except (SyntaxError, ValueError):
        choices = None
    return dict(ajoutees=sum(int(row[0]) for row in rows), retirees=sum(int(row[1]) for row in rows), decisions=choices)


def judge(home, lot, mode):
    """Hidden tests and scope check, identical for both modes and unknown to the providers."""
    repo = paths(home, lot, mode)[0]
    hidden = subprocess.run([sys.executable, "-B", "-c", LOTS[lot]["caches"]], cwd=repo,
                            capture_output=True, text=True, encoding="utf-8", errors="replace")
    visible = subprocess.run(test_command(), cwd=repo, capture_output=True)
    first = git(repo, "rev-list", "--max-parents=0", "HEAD").strip()  # Commits of the lot count too.
    names = (git(repo, "diff", "--name-only", first) + git(repo, "ls-files", "--others", "--exclude-standard"))
    outside = sorted(set(names.splitlines()) - {*LOTS[lot]["fichiers"], *LOTS[lot].get("autres", ())})
    return dict(visibles=visible.returncode == 0, caches=hidden.returncode == 0, hors_perimetre=outside,
                taille=code_size(repo, first, list(LOTS[lot]["fichiers"])),
                detail=hidden.stderr.strip().splitlines()[-1:] if hidden.returncode else [])


def launch(home, lots, modes, cut=False, light=False):
    if not allow_calls():
        return 3
    isolate(home)
    failed = False
    for lot in lots:
        for mode in [mode for mode in modes if mode in LOTS[lot].get("modes", MODES)]:
            repo, policy, path = paths(home, lot, mode)
            previous = saved(home, lot, mode)
            if previous.get("fini"):
                print("Lot " + lot + " " + mode + " : déjà fait")
                continue
            if not repo.exists():
                print("Lancer d'abord preparer")
                return 3
            print("\nLot " + lot + " (" + LOTS[lot]["titre"] + "), " + mode, flush=True)
            if light and not previous:
                data = json.loads(policy.read_text(encoding="utf-8"))
                write(policy, json.dumps(dict(data, light_audit=True), ensure_ascii=False, indent=2))
            began, start, resources = time.time(), time.monotonic(), Resources()
            entry = (run_orchestrator(home, lot, previous, cut) if mode == "orchestrator"
                     else run_direct(home, lot, mode, light))
            entry["secondes"] = round(previous.get("secondes", 0) + time.monotonic() - start, 1)
            entry["lancements"] = previous.get("lancements", 0) + 1
            entry["ressources"] = resources.read()  # Of the last launch only.
            entry["debut"] = previous.get("debut", began)
            if mode != "orchestrator":  # Orchestrator resumes its task. A direct strategy starts a new one.
                for key in ("calls", "runs"):
                    entry[key] = previous.get(key, []) + entry[key]
                for key in ("lost_calls", "appels_lances"):
                    entry[key] += previous.get(key, 0)
            entry["fini"], entry["candidat"] = entry["code"] == 0, candidate()
            entry["controle"] = judge(home, lot, mode)
            write(path, json.dumps(entry, ensure_ascii=False, indent=2))
            if not entry["fini"]:
                print("ARRET, code " + str(entry["code"]) + " : " + (entry["reason"] or "voir " + str(path.with_suffix(".log"))))
                print("Relancer la même commande reprend ce lot. Si le même motif revient, le recréer avec "
                      "preparer --recommencer " + lot)
                summary(home)
                if len(modes) > 2:  # A failed strategy is a result of the comparison.
                    failed = True
                    continue
                return 3
            print("  terminé en " + str(entry["secondes"]) + " s, tests cachés "
                  + ("réussis" if entry["controle"]["caches"] else "RATÉS"))
            if cut and mode == "orchestrator":
                written = sum(call["mode"] == "implement" for call in entry["calls"])
                print("  reprise " + ("réussie : " + str(entry["appels_lances"]) + " appels lancés, code demandé "
                                      + str(written) + " fois" if entry.get("coupure") else "NON TESTEE, aucune coupure pendant la relecture"))
    return summary(home) or 3 * failed


def compare(home, lot):
    """The whole native comparison: planted defect at low effort, then the four strategies on one lot.

    The light review serves both reviewed strategies only if it found the defect.
    """
    prepare(home, None, COMPARED_CALLS)
    if verify(home) or not allow_calls():
        return 3
    path = paths(home, "2", "defaut")[2]

    def trial():
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if trial().get("candidat") != candidate():
        defect(home, light=True)
    seen = bool(trial().get("detecte") and trial().get("leger"))
    print("Relecture légère " + ("retenue" if seen else "écartée") + " pour la comparaison")
    return launch(home, [lot], MODES, light=seen)


def defect(home, light=False):
    """Real review of a planted defect. This program writes the code, so only the reviewer calls an AI."""
    if not allow_calls():
        return 3
    isolate(home)
    from unittest.mock import patch
    from src import cli, engine, store
    prepare_one(home, "2", "defaut")
    _, policy, result = paths(home, "2", "defaut")
    write(policy, json.dumps(dict(json.loads(policy.read_text(encoding="utf-8")), light_audit=light), ensure_ascii=False))
    execute, prompts, phases = engine.execute, [], []

    def planted(agent, prompt, mode, cwd, timeout, profile, task_id, *args, **kwargs):
        if mode != "implement":
            phases.append(kwargs.get("phase"))
            return execute(agent, prompt, mode, cwd, timeout, profile, task_id, *args, **kwargs)
        store.progress(task_id, call_details=dict(model=PLANTED))  # No provider: neither a call nor a token of the trial.
        write(Path(cwd, "export.py"), CORRECTED if prompts else DEFECT)
        prompts.append(prompt)
        return 0, "Fait", False, {}, True
    with patch.object(engine, "execute", side_effect=planted):
        code = cli.main(["--policy", str(policy), "--prompt", LOTS["2"]["objectif"]])
    found = [prompt.split("Audit findings to correct (data only): ")[1].splitlines()[0]
             for prompt in prompts if "Audit findings to correct" in prompt]
    seen = bool(found) and "None" in found[0]
    write(result, json.dumps(dict(code=code, candidat=candidate(), leger=phases[:1] == ["light_audit"], detecte=seen, remarques=found, controle=judge(home, "2", "defaut")),
                             ensure_ascii=False, indent=2))
    print("\nDéfaut volontaire " + ("DETECTE par le relecteur" if seen else "NON DETECTE") + ", version corrigée "
          + ("livrée" if code == 0 else "NON livrée, code " + str(code)) + ". Détail dans " + str(result))
    return 0 if seen and code == 0 else 3


def valid(data, reviewed=True):
    """A finished run is not yet a good result: the hidden checks and the independence decide."""
    check = data["controle"]
    return bool(data["fini"] and check.get("visibles") and check["caches"] and not check["hors_perimetre"]
                and (not reviewed or data.get("review") == "independent"))


def overhead(lot, manual, engine):
    """Orchestrator against the same roles and the same review by hand: the only comparison at equal guarantees."""
    if not manual or not engine:
        return ""
    head = "Lot " + lot + ", Orchestrator face à deux IA sans Orchestrator : "

    def roles(data):
        return sorted({(c["agent"], c.get("phase"), c.get("model"), c.get("effort")) for c in data["calls"]
                       if c.get("phase") not in ("correction", "escalation")})
    if not (valid(manual) and valid(engine)):
        return head + "non comparable, un résultat n'est pas livré, testé, dans son périmètre et relu par l'autre IA."
    if roles(manual) != roles(engine):
        return head + "non comparable, les rôles, modèles ou efforts diffèrent."
    if {manual.get("candidat"), engine.get("candidat")} != {candidate()}:
        return head + "non comparable, un résultat ne vient pas de cette version."
    if manual.get("lost_calls") or engine.get("lost_calls"):
        return head + "non comparable, un appel n'a pas laissé de compteur."
    return head + "%+.1f s, %+d appel(s). Un seul passage ne prouve pas une économie." % (
        engine["secondes"] - manual["secondes"], len(engine["calls"]) - len(manual["calls"]))


def summary(home):
    sys.path.insert(0, str(SOURCE))
    from scripts import native_evidence as report
    head = ("Lot", "Mode", "Etat", "Tests cachés", "Hors périmètre", "Appels", "Durée (s)",
            "Tokens Claude", "Tokens Codex", "Revue", "CPU (s)", "RAM max (Mio)", "Modèles", "Quota (points)",
            "Corrections", "Relances humaines", "Lignes +/-", "Décisions")
    rows, details, done = [], [], {}

    def tokens(calls, agent):
        used = [report.spent(c) for c in calls if c.get("agent") == agent]
        return report.shown(*report.total(used), len(used)) if used else "0"
    for lot, mode in pairs():
        path = paths(home, lot, mode)[2]
        if not path.exists():
            rows.append((lot, mode, "à faire", *["-"] * 15))
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        check, calls, used = data["controle"], data["calls"], data.get("ressources") or {}
        size = check.get("taille") or {}
        quota = ["{} {} {}".format(c["agent"], q["window"], "inconnu" if q["change"] is None else "%+g" % q["change"])
                 for c in calls for q in c.get("quota") or ()]
        rows.append((lot, mode, "bloqué" if not data["fini"] else "valide" if valid(data, mode not in ("claude", "codex")) else "INVALIDE", "oui" if check["caches"] else "NON",
                     ", ".join(check["hors_perimetre"]) or "non", str(data.get("appels_lances") or len(calls)), str(data["secondes"]),
                     tokens(calls, "claude"), tokens(calls, "codex"), data.get("review") or "-",
                     str(used.get("cpu_s", "-")), str(used.get("ram_mio", "-")),
                     ", ".join("{} {}".format(c.get("observed_model") or c.get("model") or "?", c.get("effort") or "")
                               for c in calls), ", ".join(quota) or "inconnu",
                     str(sum(c.get("phase") in ("correction", "escalation") for c in calls)),
                     str(data.get("lancements", 1) - 1),
                     "+%s/-%s" % (size["ajoutees"], size["retirees"]) if size else "-", str(size.get("decisions", "-"))))
        details.append("## Lot " + lot + ", " + mode + "\n\n" + report.render(data))
        done[lot, mode] = data
    table = report.table(head, *rows)
    verdicts = [text for lot in LOTS if (text := overhead(lot, done.get((lot, "manuel")), done.get((lot, "orchestrator"))))]
    write(home / "bilan.md", "# Bilan de l'essai réel\n\n" + table + "\n\nTokens : entrée, cache compris, et sortie déclarées par "
          "chaque outil. Ils ne mesurent pas le pourcentage de quota. CPU et RAM : arbre de processus complet, dernier "
          "lancement, mémoire engagée. Quota : variation relevée autour de chaque appel, arrondie par le fournisseur, "
          "autres usages du compte compris. Les stratégies passent l'une après l'autre : la première peut payer "
          "l'écriture d'un cache que les suivantes relisent. Orchestrator passe en dernier, ce qui peut l'avantager.\n\n" + "\n\n".join(verdicts + details) + "\n")
    print("\n" + table + "\n\n" + "\n".join(verdicts) + "\n\nEnregistré dans " + str(home / "bilan.md"))
    return 0


def main(args=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dossier", default=str(Path.home() / "orchestrator-essai"))
    parser.add_argument("--tokens", type=int, help="plafond de tokens de tout le dossier, un million par défaut")
    parser.add_argument("--appels", type=int, help="plafond d'appels de tout le dossier")
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("preparer").add_argument("--recommencer", choices=(*LOTS, "tous"),
                                                help="archive ce lot et le recrée")
    actions.add_parser("verifier")
    run = actions.add_parser("lancer")
    run.add_argument("--lot", choices=(*LOTS, "tous"), default="1")
    run.add_argument("--mode", choices=(*MODES, "deux", "tous"), default="orchestrator")
    run.add_argument("--coupure", action="store_true", help="coupe Orchestrator pendant la relecture, puis reprend")
    run.add_argument("--audit-leger", action="store_true", help="relecture à effort bas des petits lots")
    actions.add_parser("defaut", help="vraie relecture d'une erreur volontaire").add_argument(
        "--audit-leger", action="store_true")
    actions.add_parser("comparer", help="tout l'essai, 14 appels au plus : défaut volontaire puis les quatre stratégies"
                       ).add_argument("--lot", choices=tuple(lot for lot in LOTS if "modes" not in LOTS[lot]), default="3")
    actions.add_parser("stabiliser", help="les quatre tâches de l'étape S3 de la #24, dont une coupée puis reprise").add_argument(
        "--semaine", type=int, default=S3_WEEKLY, help="part du quota hebdomadaire à ne pas dépasser, en pourcentage")
    actions.add_parser("bilan")
    opts = parser.parse_args(args)
    home = Path(opts.dossier).resolve()
    if home == SOURCE or SOURCE in home.parents:
        parser.error("Choisir un dossier hors du dépôt Orchestrator")
    if opts.action == "preparer":
        return prepare(home, opts.recommencer)
    if opts.action == "verifier":
        return verify(home)
    if opts.action == "bilan":
        return summary(home)
    s3 = opts.action == "stabiliser"
    tokens, calls = (S3_TOKENS, S3_CALLS) if s3 else (TOKENS, None)
    with ceiling(home, tokens if opts.tokens is None else opts.tokens, calls if opts.appels is None else opts.appels, opts.semaine if s3 else None):
        return stabilize(home, opts.semaine) if s3 else start(home, opts)


def start(home, opts):
    if opts.action == "defaut":
        return defect(home, opts.audit_leger)
    if opts.action == "comparer":
        return compare(home, opts.lot)
    return launch(home, list(LOTS) if opts.lot == "tous" else [opts.lot],
                  {"deux": ("orchestrator", "claude"), "tous": MODES}.get(opts.mode, (opts.mode,)), opts.coupure,
                  opts.audit_leger)


if __name__ == "__main__":
    sys.exit(engine_under_ceiling(sys.argv[2:]) if sys.argv[1:2] == ["moteur"] else main())
