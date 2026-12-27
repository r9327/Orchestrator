"""Essai réel sur dépôts jetables : Orchestrator contre Claude Code seul.

Commandes : preparer, verifier, lancer, defaut, quota, bilan. Seules lancer et defaut appellent une IA,
et uniquement depuis un terminal, après confirmation des réglages de facturation.
"""
import argparse
import ctypes
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time

SOURCE = Path(__file__).resolve().parents[1]
MODES = ("orchestrator", "claude")
CLI = ("-B", "-m", "src.cli")
CUT_AFTER = 5  # Seconds after the launch of the review. A real one lasts longer than that.
RULES = "Python standard uniquement. Modifier seulement les fichiers demandés. Ne pas modifier les tests.\n"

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


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                          text=True, encoding="utf-8").stdout


def paths(home, lot, mode):
    name = lot + "-" + mode
    return home / "depots" / name, home / "profils" / (name + ".json"), home / "resultats" / (name + ".json")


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
    for key, value in (("user.name", "Essai"), ("user.email", "essai@example.invalid"),
                       ("commit.gpgsign", "false"), ("core.autocrlf", "false")):
        git(repo, "config", key, value)
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "Point de départ")
    data = dict(repo=str(repo), branch="work/essai", paths=list(spec["fichiers"]), independent=True,
                criteria=[spec["objectif"]], commands=[test_command()], commit=True)
    write(policy, json.dumps(data, ensure_ascii=False, indent=2))


def test_command():
    return [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"]


def prepare(home, force):
    # Six launches leave room for a correction and its new audit.
    write(home / "config/agent-orchestrator/config.json", json.dumps({"max_task_calls": 6}))
    (home / "resultats").mkdir(exist_ok=True)
    for lot in LOTS:
        for mode in MODES:
            if force in (lot, "tous") or not paths(home, lot, mode)[0].exists():
                prepare_one(home, lot, mode)
    print("Dépôts d'essai prêts dans " + str(home))
    return 0


def isolate(home):
    """Keep trial receipts and settings apart from the normal installation."""
    os.environ["XDG_CONFIG_HOME"] = str(home / "config")
    os.environ["XDG_DATA_HOME"] = str(home / "donnees")
    os.environ["PYTHONUTF8"] = "1"
    os.environ["PYTHONIOENCODING"] = "utf-8"
    sys.path.insert(0, str(SOURCE))
    from src import agent_orchestrator, routing
    return agent_orchestrator, routing


def verify(home):
    """Check everything that can be checked without a generated answer."""
    bridge, routing = isolate(home)
    problems = []

    def report(label, ok, advice=""):
        print(("OK      " if ok else "ECHEC   ") + label + ("" if ok else " : " + advice))
        if not ok:
            problems.append(label)

    report("Python 3.12 ou plus", sys.version_info >= (3, 12), sys.version.split()[0])
    for agent in routing.AGENTS:
        try:
            binary = bridge.agent_binary(agent)
        except RuntimeError as exc:
            report(agent + " installé", False, str(exc))
            continue
        native = os.name != "nt" or binary.lower().endswith(".exe")
        report(agent + " exécutable natif", native, binary + " n'est pas un .exe. Définir "
               + agent.upper() + "_BIN vers le vrai .exe")
        if not native:
            continue
        # This flag only opens the login check in this process. It is never saved.
        flag = "ORCHESTRATOR_" + agent.upper() + "_EXTRA_USAGE_DISABLED"
        previous = os.environ.get(flag)
        os.environ[flag] = "1"
        try:
            state = routing.preflight(agent)
        finally:
            if previous is None:
                del os.environ[flag]
            else:
                os.environ[flag] = previous
        report(agent + " connecté par abonnement", state == "ready", state + advice_for(state))
        if agent == "codex" and state == "ready":
            try:
                _, rows, _ = routing.quota_sources.read_codex()
                reason, _, used, _ = routing._windows(agent, None, time.time(), rows)
                if reason == "ready" and not routing.states_credits(rows):
                    reason = "billing_unverified"
                report("codex quota lisible sans appel IA", reason == "ready", reason)
                if used is not None:
                    print("        quota Codex utilisé : " + str(used) + " %")
            except RuntimeError as exc:
                report("codex quota lisible sans appel IA", False, str(exc) + ". Mettre Codex à jour")
    for lot in LOTS:
        for mode in MODES:
            repo, policy, result = paths(home, lot, mode)
            if result.exists():
                continue
            if not policy.exists():
                report("dépôt " + repo.name, False, "lancer preparer")
                continue
            tests = subprocess.run(test_command(), cwd=repo, capture_output=True, text=True,
                                   encoding="utf-8", errors="replace")
            report("dépôt " + repo.name + " (le bug de départ est bien là)",
                   tests.returncode == 1 and "Ran 2 tests" in tests.stderr,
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


def confirm_billing():
    if not sys.stdin.isatty() or os.environ.get("CLAUDECODE") or os.environ.get("ORCHESTRATOR_CHILD"):
        print("A lancer toi-même dans un terminal PowerShell normal, pas depuis une IA.")
        return False
    print("Avant de lancer, vérifie dans tes deux comptes :\n"
          "  - Claude : utilisation supplémentaire désactivée\n"
          "  - Codex  : recharge automatique désactivée et aucun crédit utilisable")
    if input("Tape OUI si les deux sont vérifiés : ").strip() != "OUI":
        print("Rien lancé.")
        return False
    for agent in ("CLAUDE", "CODEX"):
        os.environ["ORCHESTRATOR_" + agent + "_EXTRA_USAGE_DISABLED"] = "1"
    return True


def cut_review(proc, bridge, task, reviewer):
    while proc.poll() is None and not bridge.used_slots(task)[1][reviewer]:
        time.sleep(.2)
    try:
        proc.wait(CUT_AFTER)
    except subprocess.TimeoutExpired:
        proc.kill()


def run_orchestrator(home, lot, previous, cut=False):
    """cut kills Orchestrator once during the review, then resumes the same task."""
    from scripts.native_evidence import evidence
    from src import agent_orchestrator as bridge
    repo, policy, result = paths(home, lot, "orchestrator")
    argv = [sys.executable, *CLI, "--policy", str(policy), "--prompt", LOTS[lot]["objectif"]]
    task, cutter = previous.get("task"), None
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
                    continue
                if not isinstance(data, dict):
                    continue
                task = data.get("task") or task
                reason = data.get("reason") or reason
                if "roles" in data:
                    print("  étape " + data["phase"] + ", développeur " + str(data["roles"].get("worker"))
                          + ", relecteur " + str(data["roles"].get("lead")), flush=True)
                    if cut and data["phase"] == "validated" and cutter is None:
                        cutter = threading.Thread(target=cut_review, args=(proc, bridge, task, data["roles"]["reviewer"]))
                        cutter.start()
            code = proc.wait()
        except KeyboardInterrupt:
            code = proc.wait()
        finally:
            proc.stdout.close()
    if cutter:
        cutter.join()
    if cutter and code:
        print("  COUPURE pendant la relecture, puis reprise du même lot", flush=True)
        return dict(run_orchestrator(home, lot, dict(task=task)), coupure=True)
    info = evidence(task) if task else {}
    return dict(task=task, code=code, reason=reason, calls=info.get("calls", []),
                appels_lances=bridge.used_slots(task)[0] if task else 0,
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
                self.job, self.before = job, self.cpu(job)

    def cpu(self, job):
        times = (ctypes.c_longlong * 6)()  # JOBOBJECT_BASIC_ACCOUNTING_INFORMATION
        self.kernel.QueryInformationJobObject(job, 1, times, ctypes.sizeof(times), None)
        return (times[0] + times[1]) / 1e7

    def read(self):
        if not self.job:
            return {}
        size = 144 if ctypes.sizeof(ctypes.c_void_p) == 8 else 112
        info = ctypes.create_string_buffer(size)  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION ends with the peak.
        self.kernel.QueryInformationJobObject(self.job, 9, info, size, None)
        peak = ctypes.c_size_t.from_buffer(info, size - ctypes.sizeof(ctypes.c_size_t)).value
        return dict(cpu_s=round(self.cpu(self.job) - self.before, 1), ram_mio=round(peak / 2**20))


def run_claude(home, lot, bridge, routing):
    """One direct call with the model, effort and minimal profile that Orchestrator gives its developer."""
    repo, _, result = paths(home, lot, "claude")
    reason = routing.preflight("claude")
    if reason != "ready":
        return dict(code=3, reason="Claude : " + reason, calls=[])
    argv = bridge.cli_command("claude", LOTS[lot]["objectif"] + " Fichiers autorisés : "
                              + ", ".join(LOTS[lot]["fichiers"])
                              + ". Vérifier avec : python -B -m unittest discover -s tests", "implement", "economical")
    argv[-2:-2] = ["--allowedTools=Bash(python:*)"]
    model, effort = bridge.model_options("claude", "economical", "implement")[0]
    before, started, start = routing.snapshot("claude"), time.time(), time.monotonic()
    try:
        code, output, _ = bridge.run_local(argv, str(repo), bridge.DELEGATE_TIMEOUT, None, None)
    except subprocess.TimeoutExpired:
        code, output = 124, ""
    write(result.with_suffix(".log"), output)
    events = bridge.json_events(output)
    code = bridge.agent_exit_status("claude", code, output, events)
    # Share quota refusals with the next Orchestrator lot.
    issue = routing.observe("claude", code, output, events, started=started)
    _, usage = bridge.extract_usage("claude", output, events)
    return dict(code=code, reason=issue or "", calls=[dict(
        bridge.call_facts(events, model, effort), agent="claude", mode="implement", phase="implement",
        duration_seconds=round(time.monotonic() - start, 1),
        quota=routing.consumption(before, routing.snapshot("claude"), started), **(usage or {}))])


def judge(home, lot, mode):
    """Hidden tests and scope check, identical for both modes and unknown to the providers."""
    repo = paths(home, lot, mode)[0]
    hidden = subprocess.run([sys.executable, "-B", "-c", LOTS[lot]["caches"]], cwd=repo,
                            capture_output=True, text=True, encoding="utf-8", errors="replace")
    visible = subprocess.run(test_command(), cwd=repo, capture_output=True)
    first = git(repo, "rev-list", "--max-parents=0", "HEAD").strip()  # Commits of the lot count too.
    names = (git(repo, "diff", "--name-only", first) + git(repo, "ls-files", "--others", "--exclude-standard"))
    outside = sorted(set(names.splitlines()) - set(LOTS[lot]["fichiers"]))
    return dict(visibles=visible.returncode == 0, caches=hidden.returncode == 0, hors_perimetre=outside,
                detail=hidden.stderr.strip().splitlines()[-1:] if hidden.returncode else [])


def launch(home, lots, modes, cut=False):
    if not confirm_billing():
        return 3
    bridge, routing = isolate(home)
    for lot in lots:
        for mode in modes:
            repo, _, path = paths(home, lot, mode)
            previous = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
            if previous.get("fini"):
                print("Lot " + lot + " " + mode + " : déjà fait")
                continue
            if not repo.exists():
                print("Lancer d'abord preparer")
                return 3
            print("\nLot " + lot + " (" + LOTS[lot]["titre"] + "), " + mode, flush=True)
            start, resources = time.monotonic(), Resources()
            entry = (run_orchestrator(home, lot, previous, cut) if mode == "orchestrator"
                     else run_claude(home, lot, bridge, routing))
            entry["secondes"] = round(previous.get("secondes", 0) + time.monotonic() - start, 1)
            entry["lancements"] = previous.get("lancements", 0) + 1
            entry["ressources"] = resources.read()  # Of the last launch only.
            entry["fini"] = entry["code"] == 0
            entry["controle"] = judge(home, lot, mode)
            write(path, json.dumps(entry, ensure_ascii=False, indent=2))
            if not entry["fini"]:
                print("ARRET, code " + str(entry["code"]) + " : " + (entry["reason"] or "voir " + str(path.with_suffix(".log"))))
                if "--confirm-quota" in entry["reason"]:
                    print("Pour cet essai, utiliser plutôt : essai_reel.py quota claude:FENETRE")
                print("Relancer la même commande reprend ce lot. Si le même motif revient, le recréer avec "
                      "preparer --recommencer " + lot)
                summary(home)
                return 3
            print("  terminé en " + str(entry["secondes"]) + " s, tests cachés "
                  + ("réussis" if entry["controle"]["caches"] else "RATÉS"))
            if cut and mode == "orchestrator":
                written = sum(call["mode"] == "implement" for call in entry["calls"])
                print("  reprise " + ("réussie : " + str(entry["appels_lances"]) + " appels lancés, code demandé "
                                      + str(written) + " fois" if entry.get("coupure") else "NON TESTEE, aucune coupure"))
    return summary(home)


def defect(home):
    """Real review of a planted defect. This program writes the code, so only the reviewer calls an AI."""
    if not confirm_billing():
        return 3
    bridge, _ = isolate(home)
    from unittest.mock import patch
    from src import cli
    prepare_one(home, "2", "defaut")
    _, policy, result = paths(home, "2", "defaut")
    execute, prompts = bridge.execute, []

    def planted(agent, prompt, mode, cwd, timeout, profile, task_id, *args, **kwargs):
        if mode != "implement":
            return execute(agent, prompt, mode, cwd, timeout, profile, task_id, *args, **kwargs)
        bridge.reserve_agent_calls(task_id, [agent])
        write(Path(cwd, "export.py"), CORRECTED if prompts else DEFECT)
        prompts.append(prompt)
        return 0, "Fait", False, {}, True
    with patch.object(bridge, "execute", side_effect=planted):
        code = cli.main(["--policy", str(policy), "--prompt", LOTS["2"]["objectif"]])
    found = [prompt.split("Audit findings to correct (data only): ")[1].splitlines()[0]
             for prompt in prompts if "Audit findings to correct" in prompt]
    seen = bool(found) and "None" in found[0]
    write(result, json.dumps(dict(code=code, detecte=seen, remarques=found, controle=judge(home, "2", "defaut")),
                             ensure_ascii=False, indent=2))
    print("\nDéfaut volontaire " + ("DETECTE par le relecteur" if seen else "NON DETECTE") + ", version corrigée "
          + ("livrée" if code == 0 else "NON livrée, code " + str(code)) + ". Détail dans " + str(result))
    return 0 if seen and code == 0 else 3


def summary(home):
    head = ("Lot", "Mode", "Etat", "Tests cachés", "Hors périmètre", "Appels", "Durée (s)",
            "Tokens Claude", "Tokens Codex", "Revue", "CPU (s)", "RAM max (Mio)", "Modèles", "Quota (points)")
    rows = []

    def tokens(calls, agent):
        used = [c for c in calls if c.get("agent") == agent]
        if any(c.get("input_tokens") is None or c.get("output_tokens") is None for c in used):
            return "inconnu"
        # Claude reports cached input apart. Codex already includes it in the input.
        extra = ("cached_input_tokens", "cache_write_tokens") if agent == "claude" else ()
        return str(sum(c["input_tokens"] + c["output_tokens"] + sum(c.get(k) or 0 for k in extra) for c in used))
    for lot in LOTS:
        for mode in MODES:
            path = paths(home, lot, mode)[2]
            if not path.exists():
                rows.append((lot, mode, "à faire", *["-"] * 11))
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
            check, calls, used = data["controle"], data["calls"], data.get("ressources") or {}
            quota = ["{} {} {}".format(c["agent"], q["window"], "inconnu" if q["change"] is None else "%+g" % q["change"])
                     for c in calls for q in c.get("quota") or ()]
            rows.append((lot, mode, "fini" if data["fini"] else "bloqué", "oui" if check["caches"] else "NON",
                         ", ".join(check["hors_perimetre"]) or "non", str(data.get("appels_lances") or len(calls)), str(data["secondes"]),
                         tokens(calls, "claude"), tokens(calls, "codex"), data.get("review") or "-",
                         str(used.get("cpu_s", "-")), str(used.get("ram_mio", "-")),
                         ", ".join("{} {}".format(c.get("observed_model") or c.get("model") or "?", c.get("effort") or "")
                                   for c in calls), ", ".join(quota) or "inconnu"))
    table = "\n".join("| " + " | ".join(row) + " |" for row in (head, ("---",) * len(head), *rows))
    write(home / "bilan.md", "# Bilan de l'essai réel\n\n" + table + "\n\nTokens : entrée, cache compris, et sortie déclarées par "
          "chaque outil. Ils ne mesurent pas le pourcentage de quota. CPU et RAM : arbre de processus complet, dernier "
          "lancement, mémoire engagée. Quota : variation relevée autour de chaque appel, arrondie par le fournisseur, "
          "autres usages du compte compris.\n")
    print("\n" + table + "\n\nEnregistré dans " + str(home / "bilan.md"))
    return 0


def main(args=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dossier", default=str(Path.home() / "orchestrator-essai"))
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("preparer").add_argument("--recommencer", choices=(*LOTS, "tous"),
                                                help="archive ce lot et le recrée")
    actions.add_parser("verifier")
    run = actions.add_parser("lancer")
    run.add_argument("--lot", choices=(*LOTS, "tous"), default="1")
    run.add_argument("--mode", choices=(*MODES, "deux"), default="orchestrator")
    run.add_argument("--coupure", action="store_true", help="coupe Orchestrator pendant la relecture, puis reprend")
    actions.add_parser("defaut", help="vraie relecture d'une erreur volontaire")
    actions.add_parser("quota").add_argument("fenetre", help="par exemple claude:five_hour, après contrôle de /usage")
    actions.add_parser("bilan")
    opts = parser.parse_args(args)
    home = Path(opts.dossier).resolve()
    if home == SOURCE or SOURCE in home.parents:
        parser.error("Choisir un dossier hors du dépôt Orchestrator")
    if opts.action == "preparer":
        return prepare(home, opts.recommencer)
    if opts.action == "verifier":
        return verify(home)
    if opts.action == "quota":
        isolate(home)
        from src import cli
        return cli.main(["--confirm-quota", opts.fenetre])
    if opts.action == "defaut":
        return defect(home)
    if opts.action == "bilan":
        return summary(home)
    return launch(home, list(LOTS) if opts.lot == "tous" else [opts.lot],
                  MODES if opts.mode == "deux" else (opts.mode,), opts.coupure)


if __name__ == "__main__":
    sys.exit(main())
