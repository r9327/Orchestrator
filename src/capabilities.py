"""Read local configuration without exporting settings, URLs or credentials."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import re
import tomllib
from functools import lru_cache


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
    return result


def inventory(root, agent, requests):
    home = Path.home()
    root = Path(root)
    result = {}
    if not requests:
        return result
    if agent not in ("codex", "claude"):
        raise ValueError("Unknown provider")
    if all(key.startswith("tool:") and key[5:] not in ("", ".", "..")
           and Path(key[5:]).name == key[5:] for key in requests):
        return {key: "AVAILABLE" if shutil.which(key[5:]) else "MISSING" for key in requests}
    kinds = {key.partition(":")[0] for key in requests}
    servers, plugins = {}, {}
    try:
        if agent == "codex":
            config = Path(os.environ.get("CODEX_HOME", home / ".codex"))
            if kinds & {"mcp", "plugin"}:
                for path in (config / "config.toml", root / ".codex/config.toml"):
                    data = read_config(path)
                    servers.update(data.get("mcp_servers", {}))
                    plugins.update(data.get("plugins", {}))
            skills = [home / ".agents/skills", root / ".agents/skills", config / "skills"]
        elif agent == "claude":
            config = Path(os.environ.get("CLAUDE_CONFIG_DIR", home / ".claude"))
            if "mcp" in kinds:
                for path in (home / ".claude.json", root / ".mcp.json"):
                    servers.update(read_config(path).get("mcpServers", {}))
            if "plugin" in kinds:
                for path in (config / "settings.json", root / ".claude/settings.json",
                             root / ".claude/settings.local.json"):
                    plugins.update(read_config(path).get("enabledPlugins", {}))
            skills = [config / "skills", root / ".claude/skills"]
    except (OSError, ValueError, TypeError):
        return {key: "UNVERIFIED" for key in requests}
    for key in requests:
        kind, _, name = key.partition(":")
        if not name or Path(name).name != name or name in (".", ".."):
            raise ValueError("Invalid capability name")
        if kind in ("agent", "command", "hook"):
            state = "UNVERIFIED"
        elif kind == "tool":
            state = "AVAILABLE" if shutil.which(name) else "MISSING"
        elif kind == "skill":
            state = "INSTALLED" if any((p / name / "SKILL.md").is_file() for p in skills) else "MISSING"
        elif kind in ("plugin", "mcp"):
            item = (plugins if kind == "plugin" else servers).get(name)
            if item is None:
                state = "MISSING"
            elif item is False:
                state = "DISABLED"
            elif item is True:
                state = "CONFIGURED"
            else:
                state = "UNVERIFIED"
        else:
            raise ValueError("Unsupported capability type")
        result[key] = state
    return result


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
    "security": ("auth|authentication|authorization|login|password|token|security|sécurité|credentials|oauth|jwt|authentification",
                   "dc3e7839b92ff62aa0b27a7fba78773ff99d43f9870b21e7cda554481dcfd48d"),
    "queries": ("sql|query|queries|pagination|requête|requêtes|postgres|sqlite|mysql",
                   "bf9c9e39dfb306f3663e974b43e01751aae9124b8cd347bac744801bacdb3bef"),
    "architecture": ("architecture|coupling|couplage|refactor|refactoring|modularity|modularité",
                   "46abba2834b396732ecab16ec36e9bfb1bfb1a8da29da492a02e54c6e55e8610"),
}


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
        terms = set(re.findall(r"[^\W_]+", (objective + " " + " ".join(policy.get("paths", []))).casefold()))
        for name, (keywords, digest) in _CHECKS.items():
            if not terms.intersection(keywords.split("|")):
                continue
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
