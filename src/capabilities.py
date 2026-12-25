"""Read local configuration without exporting settings, URLs or credentials."""
import json
import os
from pathlib import Path
import shutil
import tomllib


def read_config(path):
    if not path.is_file():
        return {}
    raw = path.read_text(encoding="utf-8-sig")
    value = tomllib.loads(raw) if path.suffix == ".toml" else json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("Invalid local configuration")
    return value


def inventory(root, agent, requests):
    home = Path.home()
    root = Path(root)
    result = {}
    if not requests:
        return result
    try:
        if agent == "codex":
            config = Path(os.environ.get("CODEX_HOME", home / ".codex"))
            user = read_config(config / "config.toml")
            local = read_config(root / ".codex/config.toml")
            servers = {**user.get("mcp_servers", {}), **local.get("mcp_servers", {})}
            plugins = {**user.get("plugins", {}), **local.get("plugins", {})}
            skills = [home / ".agents/skills", root / ".agents/skills", config / "skills"]
        elif agent == "claude":
            config = Path(os.environ.get("CLAUDE_CONFIG_DIR", home / ".claude"))
            user = read_config(home / ".claude.json")
            servers = {**user.get("mcpServers", {}), **read_config(root / ".mcp.json").get("mcpServers", {})}
            plugins = {}
            for path in (config / "settings.json", root / ".claude/settings.json",
                         root / ".claude/settings.local.json"):
                plugins.update(read_config(path).get("enabledPlugins", {}))
            skills = [config / "skills", root / ".claude/skills"]
        else:
            raise ValueError("Unknown provider")
    except (OSError, ValueError, TypeError):
        return {key: "UNVERIFIED" for key in requests}
    for key in requests:
        kind, _, name = key.partition(":")
        if not name or Path(name).name != name or name in (".", ".."):
            raise ValueError("Invalid capability name")
        if kind == "tool":
            state = "AVAILABLE" if shutil.which(name) else "MISSING"
        elif kind == "skill":
            state = "INSTALLED" if any((p / name / "SKILL.md").is_file() for p in skills) else "MISSING"
        elif kind in ("plugin", "mcp"):
            item = (plugins if kind == "plugin" else servers).get(name)
            if item is None:
                state = "MISSING"
            elif item is False or isinstance(item, dict) and item.get("enabled") is False:
                state = "DISABLED"
            elif item is True or isinstance(item, dict) and item:
                state = "CONFIGURED"
            else:
                state = "UNVERIFIED"
        else:
            raise ValueError("Unsupported capability type")
        result[key] = state
    return result


def manifest(root, agents, policy):
    specs = policy.get("capabilities", {})
    summary = {}
    for agent in set(agents):
        requests = specs.get(agent, {})
        found = inventory(root, agent, requests)
        for key, spec in requests.items():
            if spec.get("interactive"):
                found[key] = "INCOMPATIBLE"
            elif spec.get("allowed") is False:
                found[key] = "DENIED"
            if spec.get("required") and found[key] != "AVAILABLE":
                raise RuntimeError("Required capability unavailable or unverified: " + agent + " " + key)
        summary[agent] = found
    return summary
