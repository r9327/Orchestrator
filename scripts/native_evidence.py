"""Read-only evidence and cost report of a native run, without any AI call.

Never prints prompts, config, raw logs or session IDs.
"""
import argparse
import contextlib
import json
from pathlib import Path
import re
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import process, store
from src.validation import audit_passed


def finding(text):
    """A finding of a review, without the values that a reviewer could have quoted from the settings of the project."""
    return " ".join(process.redacted(re.sub(
        r"(?i)([\w-]*(?:password|passwd|secret|token|api[_-]?key)[\w-]*[\"'`]?\s*[:=]\s*)(\"[^\"]*\"|'[^']*'|[^\s,;)]+)", r"\1***", text), 4000).split())


def evidence(task):
    path = Path(store.USAGE_DB).resolve()
    if not path.is_file():
        return {"status": "NOT_RUN"}
    with contextlib.closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='progress'").fetchone():
            return {"status": "NOT_RUN"}
        row = db.execute("SELECT state FROM progress WHERE task_id=?", (task,)).fetchone()
        if not row:
            return {"status": "NOT_RUN"}
        state = json.loads(row[0])
        calls = []
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='agent_calls'").fetchone():
            for record in db.execute("SELECT * FROM agent_calls WHERE task_id=? ORDER BY id", (task,)):
                fields = ("agent", "mode", "duration_seconds", "exit_code", "timed_out",
                          "acceptance_status", *store.USAGE_FIELDS)
                call = {k: record[k] for k in ("model", *fields) if k in record.keys()}
                call.update(json.loads(record["details_json"] or "{}") if "details_json" in record.keys() else {},
                            model=call.get("model"))
                calls.append(call)
        runs = [json.loads(data) for data, in db.execute("SELECT data FROM runs WHERE task_id=?", (task,))] if db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='runs'").fetchone() else []
        refused = [review["findings"] for lot in [*state.get("history", ()), state] for review in lot.get("reviews") or ()]
        return dict(status="RECORDED", calls=calls, runs=runs, index=state.get("index", 0), refusals=list(map(finding, refused)),
                    lost_calls=max(0, store.used_slots(task)[0] - len(calls)), sha=state.get("sha"),
                    delivery=state.get("delivery", "NOT_RUN"), ci=state.get("ci", "NOT_RUN"),
                    audit=bool(state.get("workflow") and audit_passed(state)),
                    review=state.get("review", "NOT_RUN"),
                    checks=[{k: check.get(k) for k in ("name", "status", "seconds", "no_test")}
                            for check in state.get("checks", [])])


FACT, GUESS = "démontré", "hypothèse"
PHASES = dict(plan="Planification", implement="Développement", complex="Développement", correction="Correction",
              escalation="Correction", audit="Audit", light_audit="Audit", critical_audit="Audit")
LOCAL = dict(validation="Validation", delivery="Livraison")
# Every counter of a phase, with its title. Reasoning is already part of the output.
COUNTERS = dict(seconds="Durée cumulée (s)", prompt_chars="Texte envoyé (car.)", fresh="Entrée non cachée",
                cache_read="Cache lu", cache_write="Cache écrit", reasoning="Raisonnement", output="Sortie",
                tokens="Total des tokens", child_cpu_s="CPU (s)", child_ram_mib="RAM max d'un appel (Mio)",
                steps="Étapes", files_read="Fichiers lus", files_reread="Relus", first_event_s="Premier signe (s)",
                silence_s="Plus long silence (s)")
LOCAL_COST = 0.1  # Below this share of the run, a local operation is not worth a recommendation.


def tokens(call):
    """Codex includes its cached input in the input. Claude reports it apart."""
    fresh, cached = call.get("input_tokens"), call.get("cached_input_tokens")
    if call.get("agent") == "codex" and fresh is not None:
        fresh = None if cached is None else fresh - cached
    return dict(fresh=fresh, cache_read=cached, cache_write=call.get("cache_write_tokens"),
                reasoning=call.get("reasoning_tokens"), output=call.get("output_tokens"))


def whole(call):
    """All tokens of a call: added up when each part is known, else the total that the program declared."""
    found = spent(call)
    return call.get("total_tokens") if found is None else found


def spent(call):
    """All tokens of a call, each counted once. Codex has no counter of cache writes."""
    row = tokens(call)
    if call.get("agent") == "codex":  # Its input is a total, even without the detail of the cache.
        row = dict(fresh=call.get("input_tokens"), output=row["output"])
    return None if None in (row["fresh"], row["output"]) else sum(row[key] or 0 for key in row if key != "reasoning")


def total(values, join=sum):
    """The sum of the reported values, or their maximum, and their number. Nothing reported is unknown, never zero."""
    known = [value for value in values if value is not None]
    return round(join(known), 3) if known else None, len(known)


def failed(call):
    return bool(call.get("exit_code") or call.get("timed_out"))


def label(call):
    return PHASES.get(call.get("phase") or ("implement" if call.get("mode") == "implement" else "plan"), "Autre")


def labels(calls):
    """The phase of each call, in order. An audit that follows a correction asked by another audit of its lot is a counter-audit.

    The calls of an older version do not name their lot. When a lot goes on after them, or when they developed several
    lots that could overlap, the rank of an audit is not known.
    """
    found, lots = [], {}
    mixed = sum(call.get("lot") is None and label(call) == "Développement" for call in calls) > 1
    for call in calls:
        name, lot = label(call), call.get("lot")
        past = "?" if lot is not None and None in lots else ""
        unnamed = mixed and lot is None
        reviews = "" if name == "Développement" and not unnamed else lots.get(lot, past)
        if name == "Correction" and reviews.endswith("A"):
            reviews += "C"
        elif name == "Audit":
            name = "Audit (rang inconnu)" if "AC" in reviews and unnamed or "?" in reviews and "AC" not in reviews else \
                "Contre-audit" if "AC" in reviews else name
            reviews += "A"
        lots[lot] = reviews
        found.append(name)
    return found


def quota(calls):
    """Change of each subscription counter around these calls. Other uses of the account are in it.

    Calls that ran at once saw the same change: it counts once when their readings are the same, else nobody can add them.
    """
    windows = {}
    for call in calls:
        for row in call.get("quota") or ():
            name = " ".join(dict.fromkeys(filter(None, (call["agent"], row.get("group"), row["window"]))))
            windows.setdefault(name, []).append((row.get("before_at"), row.get("after_at"), row.get("change")))
    parts = []
    for name, rows in windows.items():
        known = sum(change is not None for *_, change in rows)
        dated = sorted({row for row in rows if None not in row})
        value, _ = total([change for *_, change in dated] + [row[2] for row in rows if None in row])
        if any(later[0] < earlier[1] for earlier, later in zip(dated, dated[1:])):
            value = None
        parts.append("%s %s" % (name, "UNKNOWN" if value is None else "%+g (%d/%d)" % (value, known, len(calls))))
    return ", ".join(parts) or "UNKNOWN"


def phases(info):
    """Cost of each phase. Reading, writing and self-review of one call cannot be told apart, so they stay together."""
    groups = {}
    for name, call in zip(labels(info["calls"]), info["calls"]):
        model = " ".join(filter(None, (call.get("model"), call.get("effort"))))
        groups.setdefault((name, call["agent"], model), []).append(call)
    names = [name for name, *_ in groups]
    rows = {}
    for (name, agent, model), calls in groups.items():
        sums = {key: total(({**call, **(call.get("activity") or {}), **tokens(call), "tokens": whole(call), "seconds": call.get(
            "duration_seconds")}.get(key) for call in calls), max if key in ("child_ram_mib", "silence_s") else sum) for key in COUNTERS}
        rows[name if names.count(name) == 1 else "%s (%s %s)" % (name, agent, model)] = dict(
            phase=name, agent=agent, model=model, asked=sorted({str(call.get("phase")) for call in calls}), observed=sorted({call["observed_model"] for call in calls if call.get("observed_model")}),
            named=sum(bool(call.get("observed_model")) for call in calls), calls=len(calls), timed=all("duration" in call for call in calls), failed=sum(map(failed, calls)), quota=quota(calls), partial={
                key: known for key, (_, known) in sums.items() if 0 < known < len(calls)},
            **{key: value for key, (value, _) in sums.items()})
    for span, name in LOCAL.items():
        found = [run["spans"][span]["total"] for run in info.get("runs") or () if span in run["spans"]]
        rows[name] = dict(phase=name, agent="local", model="", calls=0, seconds=total(found)[0])
    return rows


def operations(info):
    """Local operations without double counting: the time without any of them is the engine itself, unknown for older runs."""
    rows = {}
    for run in info.get("runs") or ():
        for name, row in [*run["spans"].items(), *([("moteur", dict(count=1, seconds=run["rest"], wall=run["rest"]))] if run.get("rest") is not None else [])]:
            into = rows.setdefault(name, dict(count=0, seconds=0.0, wall=0.0))
            for key, join in (("count", sum), ("seconds", sum), ("wall", sum), ("child_cpu_s", sum), ("child_ram_mib", max)):
                if key in row or key == "wall":  # An operation that started no command has no cost of a command.
                    both = into.get(key, 0), row.get(key, row["seconds"])
                    into[key] = None if None in both else join(both)
    return rows


def recommendations(info):
    """Fixed rules over the recorded figures. No rule fires without its own evidence."""
    calls, found = info["calls"], []

    def advise(code, priority, status, cause, proof, gain, risk, action):
        found.append(dict(code=code, priority=priority, status=status, cause=cause, proof=proof, gain=gain, risk=risk,
                          action=action))
    work = operations(info)
    if not calls and not work:
        return found
    spent = sum(call.get("duration_seconds") or 0 for call in calls)
    whole = sum(run["seconds"] for run in info.get("runs") or ()) or info.get("secondes") or spent
    overlap = "provider" in work and work["provider"]["wall"] < 0.99 * work["provider"]["seconds"]
    audits = [call for call in calls if label(call) == "Audit"]
    reviewed = sum(call.get("duration_seconds") or 0 for call in audits)
    if audits and reviewed > whole * 0.3:
        heavy = [call for call in audits if call.get("effort") not in (None, "low")]
        advise("audit", "haute", GUESS if overlap else FACT, "La relecture indépendante pèse sur la durée",
               "%.1f s sur %.1f s, %d appel(s)" % (reviewed, whole, len(audits)),
               "UNKNOWN : des appels se chevauchent" if overlap else "Au plus ces %.1f s, le gain réel reste à mesurer" % reviewed,
               "Un effort plus bas peut laisser passer un défaut" if heavy else "La supprimer retirerait la garantie",
               "light_audit pour les petits lots ordinaires, après l'essai du défaut volontaire" if heavy
               else "Garder l'effort actuel et regrouper les petits changements d'un même objectif")
    extra = [call for call, name in zip(calls, labels(calls)) if name in ("Correction", "Contre-audit")]
    if extra:
        advise("correction", "haute", FACT, "Des lots ont été corrigés ou relus de nouveau",
               "%d appel(s) en plus, %.1f s" % (len(extra), sum(call.get("duration_seconds") or 0 for call in extra)),
               "La relecture qui a refusé, pour un constat qu'un contrôle local arrêterait ; la correction reste nécessaire", "Une correction utile n'est pas à éviter",
               "Lire les constats ; si l'un revient, ajouter au projet le test ou la règle locale qui l'arrête avant la relecture")
    broken = sum(map(failed, calls))
    if broken:
        advise("failed", "haute", FACT, "Des appels ont échoué après leur lancement", "%d appel(s)" % broken,
               "Leur durée et leurs tokens", "Aucun", "Traiter le motif affiché avant de relancer")
    if info.get("lost_calls"):
        advise("lost", "haute", FACT, "Des appels lancés n'ont laissé aucun compteur",
               "%d appel(s) réservé(s) sans mesure" % info["lost_calls"], "Inconnu", "Le coût total est sous-estimé",
               "Ne pas conclure sur l'économie de ce lot")
    seen = [(call, call.get("activity") or {}) for call in calls]
    refused = sum(item.get("refused") or 0 for _, item in seen)
    if refused:
        advise("refused", "moyenne", FACT, "L'IA a demandé des commandes refusées", "%d refus" % refused,
               "Jusqu'à une étape par refus", "Autoriser trop large affaiblirait les protections",
               "Autoriser seulement la commande de test approuvée, ou rappeler qu'elle sera lancée ensuite")
    reread = sum(item.get("files_reread") or 0 for _, item in seen)
    if reread:
        advise("reread", "moyenne", FACT, "Des fichiers ont été relus dans le même appel", "%d fichier(s)" % reread,
               "Une étape par relecture évitable", "Une relecture après modification est utile",
               "Découper le lot si le nombre augmente")
    for call, item in seen:
        cached, steps = call.get("cached_input_tokens") or 0, item.get("steps")
        if steps and steps > 3 and cached > 10 * (tokens(call)["output"] or 0):
            advise("steps", "moyenne", FACT, "Le contexte est renvoyé à chaque étape (%s)" % label(call).lower(),
                   "%d étapes, %d tokens relus en cache" % (steps, cached), "Environ %d tokens de cache par étape évitée"
                   % (cached // steps), "Le poids du cache dans le quota est inconnu",
                   "Fournir d'emblée les petits fichiers utiles")
    loaded = [(call, call["loaded"], item.get("tools")) for call, item in seen if call.get("loaded")]
    unused = [(kinds, used) for _, kinds, used in loaded
              if used is not None and kinds.get("tools", 0) > 2 * len(used)]
    if unused:
        kinds, used = unused[0]
        advise("extensions", "basse", GUESS, "Plus d'outils sont déclarés que d'outils utilisés",
               ", ".join("%s %s" % (count, name) for name, count in kinds.items()) + " ; utilisés : "
               + (", ".join(sorted(used)) or "aucun"),
               "Inconnu : leur part du contexte n'est pas exposée", "Un outil retiré peut manquer au développeur",
               "Comparer un appel avec --tools limité avant de changer le profil")
    for name in work:
        tool, _, outcome = name.rpartition(" ")
        if name == "gitleaks failed":
            advise("secrets", "haute", FACT, "La recherche de secrets a échoué pendant la tâche", "gitleaks : %d échec(s), depuis le début" % work[name]["count"],
                   "Un secret arrêté avant la relecture et le commit", "Aucun tant que gitleaks reste actif : un changement non contrôlé n'est alors ni relu ni livré",
                   "Aucune pour cette tâche livrée, sauf si gitleaks a été désactivé avant la livraison : son changement n'a alors pas été contrôlé" if info.get("sha") or info.get("delivery") == "STAGED" else "Si la tâche est arrêtée, vérifier le programme et gitleaks.toml, puis reprendre")
        elif outcome in ("failed", "skipped"):
            advise("tool", "moyenne", FACT, "Un outil local n'a pas répondu" if outcome == "failed" else "Trop de fichiers pour un outil local",
                   "%s : %d fois" % (tool, work[name]["count"]), "Un contexte plus court et plus exact",
                   "Aucun : le moteur a utilisé son propre moyen", "Vérifier sa version, ou le désactiver dans config.json"
                   if outcome == "failed" else "Découper le changement en lots plus petits")
    local = {name: min(row["seconds"], row["wall"]) for name, row in work.items() if name != "provider"}
    worst = max(local, key=local.get, default=None)
    if worst and local[worst] > LOCAL_COST * whole:
        advise("local", "moyenne", FACT, "Une opération locale pèse sur la durée",
               "%s : %.1f s sur %.1f s" % (worst, local[worst], whole), "Au plus cette durée, aucun token",
               "C'est souvent une protection ou un test obligatoire", "La mesurer seule avant de la modifier")
    if calls and not any(row.get("change") for call in calls for row in call.get("quota") or ()):
        advise("quota", "basse", FACT, "La variation de quota est nulle ou inconnue",
               "Compteurs arrondis au point, ou sans relevé avant l'appel", "Sans objet",
               "Conclure sur l'économie serait faux", "Comparer sur plusieurs lots, jamais en convertissant les tokens")
    return sorted(found, key=lambda row: ("haute", "moyenne", "basse").index(row["priority"]))


def shown(value, known=0, count=0):
    """A sum without all its parts is a lower bound."""
    text = "UNKNOWN" if value is None else "%.1f" % value if isinstance(value, float) else str(value)
    return ">= %s (%d/%d)" % (text, known, count) if value is not None and known < count else text


def table(*rows):
    head, *body = rows
    return "\n".join("| " + " | ".join(map(str, row)) + " |" for row in (head, ("---",) * len(head), *body))


def render(info):
    """Markdown report: phases, local operations, recommendations and limits."""
    lines = []
    for name, row in phases(info).items():
        if row["agent"] == "local":
            lines.append((name, "local", "-", "-", 0, shown(row["seconds"]), *["-"] * len(COUNTERS)))
            continue
        count = row["calls"]
        lines.append((name, row["agent"], row["model"] or "-", ", ".join(row["observed"]) or "-",
                      "%d dont %d en échec" % (count, row["failed"]) if row["failed"] else count,
                      *(shown(row[key], row["partial"].get(key, count), count) for key in COUNTERS), row["quota"]))
    parts = [table(("Phase", "IA", "Modèle et effort demandés", "Modèle observé", "Appels", *COUNTERS.values(), "Quota du compte (points)"), *lines)]
    runs = info.get("runs") or []
    if runs:
        parts.append("Contrôleur : %.1f s de CPU, %s Mio au plus. %d exécution(s), %.1f s." % (
            sum(run["cpu_s"] for run in runs), max(run["ram_mib"] for run in runs), len(runs),
            sum(run["seconds"] for run in runs)))
        parts.append(table(("Opération locale", "Nombre", "Durée propre (s)", "CPU des commandes (s)", "RAM max d'une commande (Mio)"), *(
            (name, row["count"], "%.2f" % row["seconds"], *(
                "-" if key not in row else "UNKNOWN" if row[key] is None else form % row[key]
                for key, form in (("child_cpu_s", "%.1f"), ("child_ram_mib", "%.0f"))))
            for name, row in sorted(operations(info).items(), key=lambda pair: -pair[1]["seconds"]))))
    advice = recommendations(info)
    if advice:
        parts.append(table(("Priorité", "Statut", "Cause", "Preuve", "Gain potentiel", "Risque", "Action"), *(
            [row[key] for key in ("priority", "status", "cause", "proof", "gain", "risk", "action")] for row in advice)))
    if info.get("refusals"):
        parts.append("\n".join(["Constats des relectures refusées (texte du relecteur, à relire avant de le partager) :", *("- " + text for text in info["refusals"])]))
    parts.append("Lecture, exploration, écriture et relecture se font dans le même appel : leur durée reste combinée. "
                 "Codex n'expose ni ses étapes ni les fichiers lus. L'usage réel des plugins n'est exposé par aucune IA. "
                 "Les tokens, surtout ceux du cache, ne mesurent pas le quota. Le quota est celui du compte autour des appels, entre deux "
                 "relevés récents : une autre session peut y contribuer, un changement de compte pendant la tâche fausse la somme, et la part de la phase est inconnue. Des appels simultanés "
                 "partagent la même variation : ne pas additionner les phases. La durée cumulée n'est pas le temps écoulé. UNKNOWN : aucun appel ne donne ce "
                 "compteur. >= n (a/b) : seuls a appels sur b le donnent, le total réel est plus grand.")
    return "\n\n".join(parts)


def compare(info, other):
    """Two tasks phase by phase. Only the same model and effort for the same work make figures equivalent.

    A task that was not approved, or whose calls are not all measured, saves nothing: no difference is computed.
    """
    proven = all(task.get("audit") and not task.get("lost_calls") for task in (info, other))
    sides = [{(row["phase"], row["agent"], row["model"]): row for row in phases(task).values()} for task in (info, other)]
    lines = []
    for key in dict.fromkeys([*sides[0], *sides[1]]):
        rows, cells = [side.get(key) for side in sides], []
        for counter in ("calls", "seconds", "fresh", "cache_read", "cache_write", "output"):
            values = [row and row.get(counter) for row in rows]
            parts = [row and row.get("partial", {}).get(counter) for row in rows]
            gap = proven and None not in values and values[0] and not any(parts) and (counter != "seconds" or all(row.get("timed", True) for row in rows))
            cells.append("%s / %s%s" % (*("-" if not row else shown(value, part or 0, row["calls"] if part else 0)
                                          for row, value, part in zip(rows, values, parts)),
                                        " (%+.0f %%)" % (100 * (values[1] / values[0] - 1)) if gap else ""))
        if not all(rows):
            state = "absente d'un côté"
        elif rows[0].get("asked") != rows[1].get("asked"):
            state = "indicatif : niveaux de travail différents"
        elif rows[0].get("observed") != rows[1].get("observed"):
            state = "indicatif : modèles observés différents"
        elif len(rows[0].get("observed") or ()) > 1:
            state = "indicatif : plusieurs modèles observés"
        else:  # A local phase has no model.
            state = "équivalents" if all(row.get("named", 0) == row["calls"] for row in rows) else "mêmes demandes, modèle observé incomplet"
        lines.append((key[0], " ".join(filter(None, key[1:])), state, *cells))
    states = ["Tâche %d : audit %s, livraison %s, %s appel(s) sans mesure." % (
        number, "valide" if task.get("audit") else "non validé", task.get("delivery", "NOT_RUN"), task.get("lost_calls", "UNKNOWN"))
        for number, task in enumerate((info, other), 1)]
    states += [] if proven else ["Écarts non calculés : une tâche n'est pas validée ou pas entièrement mesurée."]
    states += ["Écart de durée non calculé pour une phase mesurée par une version antérieure : elle pouvait compter la lecture du quota."] if not all(
        row.get("timed", True) for side in sides for row in side.values()) else []
    return "\n".join(states) + "\n\n" + table(
        ("Phase", "IA et modèle", "Rôles", "Appels", "Durée cumulée (s)", "Entrée non cachée", "Cache lu", "Cache écrit", "Sortie"), *lines) + (
        "\n\nPremière tâche / seconde tâche (écart). Des rôles équivalents ne suffisent pas : l'objectif, la base, les tests et "
        "l'état du cache doivent aussi être les mêmes pour attribuer un écart au moteur. Aucun chiffre ne mesure le quota.")


def tasks():
    """The names of the saved tasks of the controller. It has no verdict for those of the MCP server."""
    path = Path(store.USAGE_DB).resolve()
    if not path.is_file():
        return []
    with contextlib.closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        return [name for name, state in db.execute("SELECT task_id, state FROM progress ORDER BY task_id") if json.loads(state).get("workflow")] if db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='progress'").fetchone() else []


COSTS = ("seconds", "fresh", "cache_read", "cache_write", "output", "tokens")
ENOUGH = 10  # Accepted lots of each provider before their figures say anything about roles.


def developers(infos):
    """What a lot cost with each developer, every call counted, the refused and the failed ones too."""
    rows = {}
    for info in infos:
        calls = info["calls"]
        for lot in sorted({call["lot"] for call in calls}):
            own = [call for call in calls if call["lot"] == lot]
            written = [call for call in own if label(call) == "Développement"]
            if not written:
                continue
            first = next((call for call in written if not failed(call)), written[0])
            row = rows.setdefault((first["agent"], first.get("model") or "-", first.get("effort") or "-"), dict(
                lots=0, accepted=0, first=0, calls=[]))
            accepted = (info["delivery"] != "PUSHED" or info["ci"] == "PASS") and (
                lot < info["index"] or lot == info["index"] and info["audit"] and info["delivery"] != "NOT_RUN")
            row["lots"] += 1
            row["accepted"] += accepted
            row["first"] += accepted and not any(label(call) == "Correction" for call in own)
            row["calls"] += own
    for row in rows.values():
        measured = [dict(tokens(call), tokens=whole(call) if call["agent"] == "codex" or tokens(call)["cache_read"] is not None else call.get("total_tokens"), seconds=call.get("duration_seconds")) for call in row["calls"]]
        for key in COSTS:  # Codex has no counter of cache writes: those of Claude are then all of them.
            values = [found[key] for found, call in zip(measured, row["calls"]) if key != "cache_write" or call["agent"] == "claude"]
            row[key] = None if None in values or not row["accepted"] else sum(values) / row["accepted"]
    return rows


def overview(infos):
    # Elsewhere the cost, or the lot that caused it, is not known.
    whole_ones = [info for info in infos if info.get("calls") and not info.get("lost_calls") and all(call.get("lot") is not None for call in info["calls"])]
    rows = developers(whole_ones)
    found = [text for info in infos for text in info.get("refusals") or ()]
    return "\n\n".join([table(
        ("Développeur", "Lots", "Acceptés", "Sans correction", "Appels par lot accepté", "Durée (s)", "Entrée non cachée", "Cache lu",
         "Cache écrit", "Sortie", "Total des tokens"),
        *((" ".join(key), row["lots"], row["accepted"], "%.0f %%" % (100 * row["first"] / row["lots"]),
           "%.1f" % (len(row["calls"]) / row["accepted"]) if row["accepted"] else "UNKNOWN",
           *("UNKNOWN" if row[name] is None else "%.0f" % row[name] for name in COSTS))
          for key, row in sorted(rows.items()))),
        "%d tâche(s) du contrôleur comptées, %d écartées car mesurées en partie ou par une version antérieure. Valeurs par lot accepté, c'est-à-dire relu, livré, "
        "et avec une CI verte s'il est publié : tous les appels d'un lot développé comptent, avec les relectures, les refus et les lots non acceptés. Un défaut vu après la livraison "
        "n'est pas connu ici. Pour choisir un rôle, comparer au moins %d lots acceptés par IA, sur des tâches de même nature." % (
            len(whole_ones), len(infos) - len(whole_ones), ENOUGH), *(["\n".join(["Constats des relectures refusées, à chercher en double (texte du relecteur, à relire avant de le partager) :", *("- " + text for text in found)])] if found else [])])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", nargs="?")
    parser.add_argument("--toutes", action="store_true", help="coût d'un lot par développeur, sur toutes les tâches du contrôleur")
    parser.add_argument("--bilan", action="store_true", help="phases, opérations locales et recommandations")
    parser.add_argument("--avec", metavar="ID", help="comparer à une autre tâche, phase par phase")
    options = parser.parse_args()
    if bool(options.task) == options.toutes:
        parser.error("donner une tâche, ou --toutes")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if options.toutes:
        print(overview(list(map(evidence, tasks()))))
        sys.exit()
    result = evidence(options.task)
    found = [result, *([evidence(options.avec)] if options.avec else [])]
    if any(item["status"] == "NOT_RUN" for item in found):
        print(json.dumps({"status": "NOT_RUN"}, indent=2))
        sys.exit(3)
    print(compare(*found) if options.avec else render(result) if options.bilan else json.dumps(dict(result, refusals=len(result["refusals"])), indent=2))
