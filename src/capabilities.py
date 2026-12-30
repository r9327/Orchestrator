"""Read local configuration without exporting settings, URLs or credentials."""
import hashlib
import json
from pathlib import Path
import shutil
import re
import tomllib
from functools import lru_cache

from . import settings


def codex_config():
    return Path(settings.profile_folder("codex"), "config.toml")


def read_config(path):
    if not path.is_file():
        return {}
    stat = path.stat()
    return _catalog(path, stat.st_mtime_ns, stat.st_size, stat.st_ino, stat.st_ctime_ns)


@lru_cache(maxsize=24)
def _catalog(path, mtime, size, inode, ctime):
    # Cache only capability names and activation flags, never tokens or command arguments.
    raw = path.read_text(encoding="utf-8-sig")
    value = tomllib.loads(raw) if path.suffix == ".toml" else json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("Invalid local configuration")
    result = {}
    for key in ("mcp_servers", "mcpServers", "plugins", "enabledPlugins"):
        entries = value.get(key, {})
        if not isinstance(entries, dict):
            raise ValueError("Invalid catalog")
        result[key] = {name: item if type(item) is bool else
                       item.get("enabled", True) if isinstance(item, dict) and item else None
                       for name, item in entries.items()}
    projects = value.get("projects")  # Codex gives no rule of a project that the user marked so.
    result["untrusted"] = [path for path, item in (projects if isinstance(projects, dict) else {}).items()
                           if isinstance(item, dict) and item.get("trust_level") == "untrusted"]
    return result


def inventory(root, agent, requests):
    home, root = Path.home(), Path(root)
    if not requests:
        return {}
    if agent not in ("codex", "claude"):
        raise ValueError("Unknown provider")
    wanted = {key: key.partition(":")[::2] for key in requests}
    for kind, name in wanted.values():
        if not name or Path(name).name != name or name in (".", ".."):
            raise ValueError("Invalid capability name")
        if kind not in ("agent", "command", "hook", "tool", "skill", "plugin", "mcp"):
            raise ValueError("Unsupported capability type")
    if agent == "codex":
        config = codex_config().parent
        files = [codex_config(), root / ".codex/config.toml"]
        catalogs = dict(mcp=(files, "mcp_servers"), plugin=(files, "plugins"))
        skills = [home / ".agents/skills", root / ".agents/skills", config / "skills"]
    else:
        config = Path(settings.profile_folder("claude"))
        catalogs = dict(mcp=([home / ".claude.json", root / ".mcp.json"], "mcpServers"),
                        plugin=([config / "settings.json", root / ".claude/settings.json",
                                 root / ".claude/settings.local.json"], "enabledPlugins"))
        skills = [config / "skills", root / ".claude/skills"]
    known = {}
    try:
        for kind in catalogs.keys() & {kind for kind, _ in wanted.values()}:
            files, field = catalogs[kind]
            known[kind] = {name: item for path in files for name, item in read_config(path).get(field, {}).items()}
    except (OSError, ValueError, TypeError):
        return {key: "UNVERIFIED" for key in requests}

    def state(kind, name):
        if kind == "tool":
            return "AVAILABLE" if shutil.which(name) else "MISSING"
        if kind == "skill":
            return "INSTALLED" if any((p / name / "SKILL.md").is_file() for p in skills) else "MISSING"
        if kind not in known:
            return "UNVERIFIED"  # An agent, a command or a hook leaves no declaration to read.
        enabled = known[kind].get(name)
        if enabled is None:
            return "MISSING"
        return ("CONFIGURED" if enabled else "DISABLED") if type(enabled) is bool else "UNVERIFIED"
    return {key: state(*parts) for key, parts in wanted.items()}


def describe(root, agents, policy):
    specs = policy.get("capabilities", {})
    summary = {}
    for agent in sorted(set(agents)):
        requests = specs.get(agent, {})
        found = inventory(root, agent, requests)
        for key, spec in requests.items():
            if spec.get("interactive"):
                found[key] = "INCOMPATIBLE"
            elif spec.get("allowed") is False:
                found[key] = "DENIED"
        summary[agent] = found
    return summary


def missing(root, agents, policy, found=None):
    """Required capabilities that are not proven for each agent. A configured name is not a proof."""
    specs = policy.get("capabilities", {})
    result = {agent: [key for key, state in found.items() if specs[agent][key].get("required") and state != "AVAILABLE"]
              for agent, found in (found or describe(root, agents, policy)).items()}
    return {agent: keys for agent, keys in result.items() if keys}


def manifest(root, agents, policy):
    found = describe(root, agents, policy)
    for agent, keys in missing(root, agents, policy, found).items():
        raise RuntimeError("Required capability unavailable or unverified: " + agent + " " + keys[0])
    return found


# Standalone MIT checklists from affaan-m/ECC 88e768f5966094ce7ee163d205ce61c0a566ae31.
# They are review data only. Do not load agent instructions or executable hooks.
_CHECKS = {
    "security": (r"auth(?!or(?:s|ed|ing)?(?![a-z]))\w*|autorisations?|login\w*|passwords?|mots? de passe|credentials?|oauth\w*|jwt|token|csrf|xss|secrets?"
                 r"|(?:sql|command|code|html) injections?|injections? (?:sql|de commandes?)|permission\w*|sandbox\w*|sanitiz\w*|encrypt\w*|crypto\w*"
                 r"|chiffrement|upload(?:s|ed)?|untrusted|vulnerab\w*|vulnérab\w*|security\w*|sécurité|path traversal",
                 "dc3e7839b92ff62aa0b27a7fba78773ff99d43f9870b21e7cda554481dcfd48d"),
    "queries": ("sql|query|queries|pagination|requête|requêtes|postgres|sqlite|mysql",
                   "bf9c9e39dfb306f3663e974b43e01751aae9124b8cd347bac744801bacdb3bef"),
    "architecture": ("architecture|coupling|couplage|refactor|refactoring|modularity|modularité",
                   "46abba2834b396732ecab16ec36e9bfb1bfb1a8da29da492a02e54c6e55e8610"),
}


def mentioned(topic, text):
    """The first word of this subject in a text, or None. One rule for the light audit, the ECC checklists and the skill cards."""
    words = (text + "\n" + re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", text)).casefold()  # userLogin is about a login, and so is logIn.
    return re.search(r"(?<![^\W_])(?:%s)(?![^\W_])" % _CHECKS[topic][0], words)


def topics(objective, paths):
    """Sensitive subjects named by the request or its paths. A lexical hint, not a complete risk assessment."""
    return [name for name in _CHECKS if mentioned(name, " ".join([objective, *paths]))]


def review_checks(policy, objective, agents):
    mode = policy.get("ecc", "off")
    if mode not in ("auto", "required", "off"):
        raise ValueError("Invalid ECC policy")
    denied = any(spec.get("allowed") is False
                 for agent in agents for name, spec in policy.get("capabilities", {}).get(agent, {}).items()
                 if name.lower().split(":")[-1].split("@")[0] in
                 ("ecc", "everything-claude-code", "architect", "code-review", "security-reviewer"))
    selected = {}
    status = "DISABLED" if mode == "off" else "DENIED" if denied else "NOT_APPLICABLE"
    if status == "NOT_APPLICABLE":
        for name in topics(objective, policy.get("paths", [])):
            digest = _CHECKS[name][1]
            path = Path(__file__).with_name("ecc") / (name + ".md")
            try:
                raw = path.read_bytes()
                if hashlib.sha256(raw).hexdigest() != digest:
                    raise ValueError
                selected[name] = raw.decode()
                status = "ADVISORY"
            except (OSError, ValueError):
                selected.clear()
                status = "UNAVAILABLE"
                break
    if mode == "required" and not selected:
        raise RuntimeError("Required ECC checklist unavailable: " + status)
    return dict(mode=status, selected=list(selected)), "\n".join(selected.values())
