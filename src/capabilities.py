"""Read local configuration without exporting settings, URLs or credentials."""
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


# Words of the sensitive subjects. They forbid the light audit, and the security card adds its own words to the first list.
TOPICS = {
    "security": "auth|authentication|authorization|login|password|token|security|sécurité|credentials|oauth|jwt|authentification",
    "queries": "sql|query|queries|pagination|requête|requêtes|postgres|sqlite|mysql",
    "architecture": "architecture|coupling|couplage|refactor|refactoring|modularity|modularité",
}


def topics(objective, paths):
    """Sensitive subjects named by the request or its paths. A lexical hint, not a complete risk assessment."""
    terms = set(re.findall(r"[^\W_]+", (objective + " " + " ".join(paths)).casefold()))
    return [name for name, words in TOPICS.items() if terms.intersection(words.split("|"))]
