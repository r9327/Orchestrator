"""The skill cards: short advice of this repository, chosen by local rules, for the developer or the reviewer of one lot.

No call, no network and no file of the project decides what is loaded. A card is text: it opens no tool and no permission.
Their origin and the evidence for each of them are in docs/roadmap/22-intelligent-skills.md.
"""
import hashlib
from pathlib import Path
import re
from typing import NamedTuple

from . import search

MODES = ("off", "auto", "required")
MAX_CARDS = 2
MAX_BYTES = 4000
FOLDER = Path(__file__).with_name("skill_cards")
DOCUMENT = re.compile(r"\.(?:md|rst|txt|adoc)$", re.I)


class Card(NamedTuple):
    """When one card applies: its words are asked, or its files are named, or its code is in the changed lines.

    With stack, one of these words must also be in the request or in the files."""
    digest: str
    roles: tuple
    asks: str
    files: str = ""
    change: str = ""
    stack: tuple = ()


BOTH, DEVELOPER = ("developer", "reviewer"), ("developer",)
# In order of priority: the first ones that fit are kept.
CARDS = {
    "security": Card(
        "71e4e85ee3ba6c9207436a206b1a3f0f7f47a203009db44e88f936dca4b32ce7", BOTH,
        r"authenti\w*|authoriz\w*|autorisations?|login|passwords?|mots? de passe|credentials?|oauth\w*|jwt|csrf|xss|secrets?"
        r"|(?:sql|command|code|html) injections?|injections? (?:sql|de commandes?)|permissions?|sandbox\w*|sanitiz\w*|encrypt\w*"
        r"|chiffrement|upload(?:s|ed)?|untrusted|vulnerab\w*|vulnérab\w*|security|sécurité|path traversal",
        r"(?:^|/)(?:auth|login|security|permission|crypto)\w*(?:[./]|$)",
        r"\bsubprocess\b|os\.system|shell\s*=\s*True|\beval\(|\bexec\(|\bpickle\b|yaml\.load\(|extractall|innerHTML"
        r"|dangerouslySetInnerHTML|verify\s*=\s*False|Invoke-Expression|child_process|\bpassword|\bjwt\b|\bhmac\b"),
    "diagnosis": Card(
        "84b3d593ae6228072c6a357fa8431737bb71e6a53895b7487c9bb1db42069cda", DEVELOPER,
        r"bugs?|crash\w*|plant(?:e|ent|ages?)|r[eé]gressions?|traceback|stack trace|flaky|intermittent\w*|root cause|cause racine"
        r"|diagnos\w*|hangs?|deadlocks?|se bloque|ne (?:marche|fonctionne|s'affiche) (?:pas|plus)|no longer|does(?:n't| not) work"
        r"|not working|fails? (?:when|with|on|if)|échoue (?:quand|avec|si|sur|lorsqu\w*)"),
    "simplification": Card(
        "0fb9795a28b92f2a3bcb286fbc94b5dd947e314e67d19f31c72110a19a08ebe4", BOTH,
        r"refactor\w*|restructur\w*|simplif\w*|dedup\w*|dédupli\w*|decoupl\w*|découpl\w*|dead code|code mort|modulari\w*"
        r"|sans changer le comportement|without changing (?:the |its )?behaviou?r"),
    "performance": Card(
        "0f99796badef57fc13f1031ec85456aa428f7419ebd74102931ce5f162e0db49", DEVELOPER,
        r"performances?|slow(?:er|ly|ness)?(?!-)|lent(?:e|s|es|eurs?)?|latenc\w*|optimi[sz]\w*|speed up|accél[éeè]r\w*|faster"
        r"|plus rapides?|(?:reduce|réduis|réduire|diminue\w*) (?:the |le |la )?(?:time|temps|durée)|bottlenecks?|goulots?|memory usage|consommation mémoire|throughput"),
    "sqlite": Card(
        "9ec94349a87a84f1b419fb68ed4b15279b2a7021d42b86e7fa08791bae7ba8d9", BOTH,
        r"sqlite3?|sql|databases?|bases? de données|transactions?|migrations?|tables?|requêtes?|quer(?:y|ies)|colonnes?|columns?",
        change=r"\.execute(?:many|script)?\(|\.commit\(|\bsqlite3\.|\bBEGIN\b|\bPRAGMA\b|\b(?:CREATE|ALTER) TABLE\b",
        stack=("sqlite3", "sqlite", "aiosqlite")),
    "qt": Card(
        "a13543674860438ed375d6199d21bad16be17e97da067000447c1bf74b6b87b9", BOTH, r"qt\d?|pyside\d?|pyqt\d?|qml|qthread|qwidget", r"\.(?:pyw?|qml|ui|qss)$",
        stack=("PySide6", "PySide2", "PyQt6", "PyQt5", "PySide", "PyQt", "Qt", "QML")),
    "windows": Card(
        "35972f25154b6f115e53d9b9db686f55a39117d5977b1f994e262b6346630f4b", BOTH, r"powershell|pwsh|cmd\.exe", r"\.(?:ps1|psm1|psd1|bat|cmd)$"),
    "web_ui": Card(
        "e4443d62fb0c50a06c67f61b0d0a389ca1ffefa2d20ca18001d70acf424eb45d", BOTH, r"react|svelte|css|wcag|aria", r"\.(?:tsx|jsx|vue|svelte|html?|css|scss)$"),
    "failures": Card(
        "fdbea36ac82f4d8a3ffbfc14becedd622af7615176208fed6d8d15a4fcd4a2ed", BOTH,
        r"retr(?:y|ies)|fallbacks?|timeouts?|swallow\w*|silently|silencieu\w*|error handling|gestion des erreurs",
        change=r"\bexcept\b|\bcatch\b|suppress\(|ignore_errors|SilentlyContinue|\bretr(?:y|ies)\b|\bfallback\b"),
    "limits": Card(
        "af9bac09c4d3924ea318152a2b3a6c2db689016ee730a32b3ce4a472d7afcb1c", DEVELOPER,
        r"raises?|lève(?:nt)?|valueerror|typeerror|negative|négati\w*|empty|boundar\w*|rounded|rounding|arrondi\w*|inclusive"
        r"|exclusive|at least|at most|au moins|au plus|overlap\w*|pagination"),
}


def targets(paths, located):
    """What the developer is expected to touch: the files that the request names, when a whole folder is open."""
    return located if located and any(path.endswith("/") for path in paths) else paths


def _text(name):
    """The card, only if it is exactly the approved one. A link or a wrong size is refused before any reading."""
    path = FOLDER / (name + ".md")
    if path.is_symlink() or FOLDER.is_symlink() or FOLDER.is_junction() or path.stat().st_size > MAX_BYTES:
        raise ValueError("Unexpected skill card file")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != CARDS[name].digest:
        raise ValueError("Changed skill card")
    return raw.decode("utf-8")


def _reason(card, objective, files, changed, root):
    """What makes this card useful here, or None."""
    asked = re.search(r"(?<!\w)(?:%s)(?!\w)" % card.asks, objective, re.I)
    named = card.files and next((name for name in files if re.search(card.files, name, re.I)), None)
    written = card.change and re.search(card.change, changed)
    if not (asked or named or written):
        return None
    if card.stack and not re.search(r"(?<!\w)(?:%s)(?!\w)" % "|".join(card.stack), objective, re.I):
        try:
            if not files or not search.mentions(root, set(card.stack), *files):
                return None
        except search.Incomplete:
            return None
    return "request: " + asked[0] if asked else "file: " + named if named else "change: " + written[0]


def select(policy, role, objective, files, root, diff="", kept=()):
    """Choose at most two cards for this role. Return a receipt for the state, and the text to send.

    kept names the cards that this lot already has: a correction must not lose its session for another choice.
    When the setting is off, nothing is read.
    """
    mode = policy.get("skills", "off")
    if mode == "off":
        return dict(mode="DISABLED"), ""
    changed = "\n".join(line for line in diff.splitlines() if line[:1] in ("+", "-") and line[:3] not in ("+++", "---"))
    reasons = {}
    if kept and set(kept) <= CARDS.keys():
        reasons = dict.fromkeys(kept, "already sent")
    elif not files or not all(DOCUMENT.search(name) for name in files):
        found = {name: _reason(card, objective, files, changed, root) for name, card in CARDS.items() if role in card.roles}
        reasons = {name: reason for name, reason in found.items() if reason}
    texts, left = {}, []
    try:
        if mode == "required":  # A card of the reviewer must not be found missing once the development is paid.
            for name in CARDS:
                _text(name)
        for name in reasons:
            text = _text(name)
            if len(texts) == MAX_CARDS or sum(len(part.encode()) for part in [*texts.values(), text]) > MAX_BYTES:
                left.append(name)
            else:
                texts[name] = text
    except (OSError, ValueError) as exc:
        if mode == "required":
            raise RuntimeError("Required skill card unavailable: " + name) from exc
        return dict(mode="UNAVAILABLE", role=role, selected=[]), ""
    receipt = dict(mode="ADVISORY" if texts else "NOT_APPLICABLE", role=role, selected=[
        dict(name=name, version=CARDS[name].digest[:12], bytes=len(text.encode()), reason=reasons[name]) for name, text in texts.items()])
    if left:
        receipt["left_out"] = left
    return receipt, "\n".join(texts.values())
