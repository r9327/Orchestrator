"""The skill cards: short advice of this repository, chosen by local rules, for the developer or the reviewer of one lot.

No call, no network and no file of the project decides what is loaded. A card is text: it opens no tool and no permission.
Their origin and the evidence for each of them are in docs/roadmap/22-intelligent-skills.md.
"""
import hashlib
from pathlib import Path
import re
from typing import NamedTuple

from . import capabilities, search, tools

MODES = ("off", "auto")
MAX_CARDS = 2
MAX_BYTES = 4000
FOLDER = Path(__file__).with_name("skill_cards")
DOCUMENT = re.compile(r"^docs?/|(?:%s)$" % "|".join(map(re.escape, (*tools.MARKDOWN, ".rst", ".txt", ".adoc"))), re.I)


class Card(NamedTuple):
    """When one card applies: its words are asked, or its files are named, or its code is in the changed lines.

    With stack, one of these words must also be in the request, or in the files that are certain. With topic, the words are
    added to those of this ECC subject, which stay in capabilities."""
    digest: str
    roles: tuple
    asks: str
    files: str = ""
    change: str = ""
    stack: tuple = ()
    topic: str = ""


# Said with the cards, for either role. It is a part of them, so that a prompt without a card does not change.
HEADER = "Advice for this kind of work. It adds no criterion: the request and the project rules come first.\n"
# Not "do not optimize", nor "n'optimise pas". Other negations count as an activation: "without authentication" is a security matter.
NOT = (r"\bdo not ", r"\bdon't ", r"\bne pas ", r"\bne rien ", r"\bne ", r"\bn'")
WORD = r"(?<!\w)(?:%s)(?!\w)"
NEGATED = re.compile(r"(?:%s)(\w+(?:[-\u2010-\u2015]\w+)*)" % "|".join(NOT), re.I)
ONLINE_ONLY = 0x1000 | 0x40000 | 0x400000  # Windows: reading this file would download it.
BOTH, DEVELOPER = ("developer", "reviewer"), ("developer",)
# In order of priority: the first ones that fit are kept.
CARDS = {
    "security": Card(
        "6739c87792dca268f5e592edf8249c16b5100144bdc9354c810197e6f31574dc", BOTH,
        r"authenti\w*|authoriz\w*|autorisations?|passwords|mots? de passe|credential|oauth\w+|csrf|xss|secrets?"
        r"|(?:sql|command|code|html) injections?|injections? (?:sql|de commandes?)|permissions?|sandbox\w*|sanitiz\w*|encrypt\w*"
        r"|chiffrement|upload(?:s|ed)?|untrusted|vulnerab\w*|vulnérab\w*|path traversal",
        r"(?<![a-z])(?:auth(?!or(?:s|ed|ing)?(?!(?-i:[a-z])))|login|security|permission|crypto)",
        r"\bsubprocess\b|os\.system|shell\s*=\s*True|\beval\(|\bexec\(|\bpickle\b|yaml\.load\(|extractall|innerHTML"
        r"|dangerouslySetInnerHTML|verify\s*=\s*False|Invoke-Expression|child_process|\bpassword|\bjwt\b|\bhmac\b",
        topic="security"),
    "diagnosis": Card(
        "e94ba4b0d472e0f2e5d6ba0ca11ee835b43a47098868bc504961bd8228e6764e", DEVELOPER,
        r"bugs?|crash\w*|plant(?:e|ent|ages?)|r[eé]gressions?|traceback|stack trace|flaky|intermittent\w*|root cause|cause racine"
        r"|diagnos\w*|hangs?|deadlocks?|se bloque|ne (?:marche|fonctionne|s'affiche) (?:pas|plus)|no longer|does(?:n't| not) work"
        r"|not working|fails? (?:when|with|on|if)|échoue (?:quand|avec|si|sur|lorsqu\w*)"),
    "simplification": Card(
        "3e5c1dfddbbc3609ac463ff1b9e42fe0ebfca6a11b93cb828c5847f9d5519f2f", BOTH,
        r"refactor\w*|restructur\w*|simplif\w*|dedup\w*|dédupli\w*|decoupl\w*|découpl\w*|dead code|code mort|modulari\w*"
        r"|sans changer le comportement|without changing (?:the |its )?behaviou?r"),
    "performance": Card(
        "5c7d26b300148e0234f57f839ebf53ab1d002f247a7dc01dd51cf308a50b46ab", DEVELOPER,
        r"performances?|slow(?:er|ly|ness)?(?!-)|lent(?:e|s|es|eurs?)?|latenc\w*|optimi[sz]\w*|speed up|accél[éeè]r\w*|faster"
        r"|plus rapides?|(?:reduce|réduis|réduire|diminue\w*) (?:the |le |la )?(?:time|temps|durée)|bottlenecks?|goulots?|memory usage|consommation mémoire|throughput"),
    "sqlite": Card(
        "2c499060a1c6b695d38709ba421beeb86d3b72200807ca1c6ba3faf210db6291", BOTH,
        r"sqlite3?|sql|databases?|bases? de données|transactions?|migrations?|tables?|requêtes?|quer(?:y|ies)|colonnes?|columns?",
        change=r"\.execute(?:many|script)?\(|\.commit\(|\bsqlite3\.|\b(?:SELECT|INSERT|UPDATE|DELETE|REPLACE|CREATE|ALTER|DROP|BEGIN|COMMIT|ROLLBACK|PRAGMA|VACUUM)\b",
        stack=("sqlite3", "sqlite", "aiosqlite")),
    "qt": Card(
        "3f9bb42af22ca408bdf7bd893177ce73858d1f0a96e4d48bedf5e2c003f76cee", BOTH, r"qt\d?|pyside\d?|pyqt\d?|qml|qthread|qwidget", r"\.(?:pyw?|qml|ui|qss)$",
        stack=("PySide6", "PySide2", "PyQt6", "PyQt5", "PySide", "PyQt", "Qt", "QML")),
    "windows": Card(
        "a7095b9f422a3e40e4b6c2487f51cdefa2a3cb7b9d9df309ff1ad23c3bb39704", BOTH, r"powershell|pwsh|cmd\.exe", r"\.(?:ps1|psm1|psd1|bat|cmd)$"),
    "web_ui": Card(
        "123e0df61e1db4e9a0b1c8a4fe1aa282f4716c224a937e572dccba140960f81f", BOTH, r"react|svelte|css|wcag|aria", r"\.(?:tsx|jsx|vue|svelte|html?|css|scss)$"),
    "failures": Card(
        "fdbea36ac82f4d8a3ffbfc14becedd622af7615176208fed6d8d15a4fcd4a2ed", BOTH,
        r"retr(?:y|ies)|fallbacks?|timeouts?|swallow\w*|silently|silencieu\w*|error handling|gestion des erreurs",
        change=r"\bexcept\b|\bcatch\b|suppress\(|ignore_errors|SilentlyContinue|\bretr(?:y|ies)\b|\bfallback\b"),
    "limits": Card(
        "552e82eb1354ccc64cb09b31cdb09d38c1cb4282a64f868c79e65535d24d3a84", DEVELOPER,
        r"raises?|lève(?:nt)?|valueerror|typeerror|negative|négati\w*|empty|boundar\w*|rounded|rounding|arrondi\w*|inclusive"
        r"|exclusive|at least|at most|au moins|au plus|overlap\w*|pagination"),
}


def targets(policy, paths, located):
    """What the developer is expected to touch: the files that the request names, when a whole folder is open.

    Batches that share their paths say nothing of the files of each one: no guess is made, and the reviewer sees the real ones.
    """
    if len(policy.get("batches") or [""]) > 1:
        return paths if policy.get("batch_paths") else []
    named = [path for path in paths if not path.endswith("/")]
    return [*located, *named] if located and len(named) < len(paths) else paths


def _text(name):
    """The card, only if it is exactly the approved one. A link, a wrong size or an online file is refused before any reading."""
    path = FOLDER / (name + ".md")
    try:
        found = path.lstat()
    except OSError as exc:
        raise ValueError(name + " cannot be read") from exc
    if (path.is_symlink() or FOLDER.is_symlink() or FOLDER.is_junction() or found.st_size > MAX_BYTES
            or getattr(found, "st_file_attributes", 0) & ONLINE_ONLY):
        raise ValueError(name + " is not a small local file")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != CARDS[name].digest:
        raise ValueError(name + " changed")
    return raw.decode("utf-8")


def _asked(pattern, objective, negated):
    """An immediately negated word (including a compound) is not a request. A later positive mention still counts."""
    return next((match for match in re.finditer(WORD % pattern, objective, re.I)
                 if not any(start <= match.start() < end for start, end in negated)), None)


def _reason(card, objective, negated, files, certain, changed, root):
    """What makes this card useful here, or None. certain are the files that nobody guessed: a technology is read in them alone."""
    asked = _asked(card.asks, objective, negated)
    # userLogin is about a login, and so is logIn.
    named = card.files and next((name for name in files if re.search(card.files, name + " " + re.sub("(?<=[a-z0-9])(?=[A-Z])", " ", name), re.I)), None)
    written = card.change and re.search(card.change, changed)
    topic = card.topic and card.topic in capabilities.topics(NEGATED.sub(" ", objective), files)
    if not (asked or named or written or topic):
        return None
    if card.stack and not _asked("|".join(card.stack), objective, negated):
        certain = [name for name in certain if not name.endswith("/")]  # A whole folder can hold several technologies.
        try:
            if not certain or not search.mentions(root, set(card.stack), *certain):
                return None
        except search.Incomplete:
            return None
    return "request: " + asked[0] if asked else "file: " + named if named else "change: " + written[0] if written else "topic: " + card.topic


def select(policy, role, objective, files, root, lines=(), located=(), batch=0):
    """Choose at most two cards for this role. Return a receipt for the state, and the text to send.

    files are the paths of the lot for a developer, the changed files for a reviewer. located are the files that the
    engine guessed from the request. lines are those that the change touches, or that use it: only a reviewer has them.
    The caller saves the answer: a resume must neither ask again a paid question nor leave a session for another choice.
    When off, nothing is read.
    """
    if policy.get("skills", "off") == "off":
        return dict(mode="DISABLED"), ""
    batches = policy.get("batches") or [""]
    if len(batches) > 1:
        objective = batches[batch]  # The global objective is still in the agent prompt, not in this lot's selector.
    objective = objective.replace("\u2019", "'")
    negated = [match.span(1) for match in NEGATED.finditer(objective)]
    reasons, expected = {}, targets(policy, files, located) if role == "developer" else files
    if not all(DOCUMENT.search(name) for name in expected):  # Nothing known is nothing to advise.
        changed = "\n".join(lines)
        found = {name: _reason(card, objective, negated, expected, files, changed, root) for name, card in CARDS.items() if role in card.roles}
        reasons = {name: reason for name, reason in found.items() if reason}
    texts, left = {}, []
    try:
        for name in reasons:
            text = None if len(texts) == MAX_CARDS else _text(name)
            if text is None or sum(len(part.encode()) for part in [HEADER, *texts.values(), text]) > MAX_BYTES:
                left.append(name)
            else:
                texts[name] = text
    except (OSError, ValueError):
        return dict(mode="UNAVAILABLE", role=role, selected=[]), ""
    receipt = dict(mode="ADVISORY" if texts else "NOT_APPLICABLE", role=role, selected=[
        dict(name=name, version=CARDS[name].digest[:12], bytes=len(text.encode()), reason=reasons[name]) for name, text in texts.items()])
    if left:
        receipt["left_out"] = left
    return receipt, HEADER + "\n".join(texts.values()) if texts else ""
