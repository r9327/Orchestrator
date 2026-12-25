"""Read local configuration without exporting settings, URLs or credentials."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tomllib
import zipfile
from functools import lru_cache


def read_config(path):
    if not path.is_file():
        return {}
    stat = path.stat()
    return _catalog(path, stat.st_mtime_ns, stat.st_size, stat.st_ino)


@lru_cache(maxsize=24)
def _catalog(path, mtime, size, inode):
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
            servers = {}
            if any(name.startswith("mcp:") for name in requests):
                for path in (home / ".claude.json", root / ".mcp.json"):
                    servers.update(read_config(path).get("mcpServers", {}))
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
        if key == "ecc:external":
            present = any(k.lower().split("@")[0] in ("ecc", "everything-claude-code") for k in plugins)
            state = "UNVERIFIED" if present or any(
                (folder / name / "SKILL.md").exists() for folder in skills if folder.is_dir()
                for name in _SKILL_NAMES) else "MISSING"
        elif kind in ("agent", "command", "hook"):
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


def manifest(root, agents, policy):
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
            if spec.get("required") and found[key] != "AVAILABLE":
                raise RuntimeError("Required capability unavailable or unverified: " + agent + " " + key)
        summary[agent] = found
    return summary


# Only reviewed lines are eligible. Full upstream files include model directives,
# shell snippets and delegation instructions that have no host authorization.
_EXCERPTS = {
    "search-first": ("plan", "feature integrate integration dependency nouvelle reuse", "search for existing solutions before implementing"),
    "iterative-retrieval": ("plan", "context contexte missing", "Start broad, narrow progressively"),
    "strategic-compact": ("plan", "", "Compact research context, keep implementation plan"),
    "verification-loop": ("review", "", "Phase 6: Diff Review"),
    "tdd-workflow": ("dev", "test tests bug regression", "Tests BEFORE Code"),
    "python-patterns": ("dev", "py", "Explicit is Better Than Implicit"),
    "typescript-patterns": ("dev", "ts tsx", "Validate at the Boundary, Trust Inside"),
    "golang-patterns": ("dev", "go", "Never Ignore Errors"),
    "rust-patterns": ("dev", "rs", "Model States as Enums"),
    "java-coding-standards": ("dev", "java", "Centralised Exception Handling"),
    "postgres-patterns": ("dev", "postgresql", "Equality columns first, then range columns"),
    "agents/code-reviewer": ("review", "", "Prioritize** issues that could cause bugs"),
    "agents/security-reviewer": ("review", "auth security sécurité credential", "Review high-risk areas:"),
    "agents/architect": ("review", "architecture refactor", "Evaluate technical trade-offs"),
    "agents/performance-optimizer": ("review", "performance latency cpu ram", "Identify slow code paths"),
    "commands/code-review": ("review", "", "Missing error handling"),
}

_SKILL_NAMES = {prefix + k for k in _EXCERPTS if "/" not in k for prefix in ("", "ecc-")}
_RESTRICTED = {"ecc", "everything-claude-code", *_SKILL_NAMES, *(k.split("/")[-1] for k in _EXCERPTS)}


@lru_cache(maxsize=1)
def _resources(path, stamp):
    from . import ecc_install
    names = {(key + ".md" if "/" in key else "skills/" + key + "/SKILL.md"): key
             for key in _EXCERPTS}
    names["scripts/lib/context-retrieval.js"] = "ranker"
    lines = ecc_install.resources(path, names)
    if hashlib.sha256(lines["ranker"].encode()).hexdigest() != ecc_install.PIN["ranker_sha256"]:
        raise ValueError("Unexpected ECC ranker")
    for key, (_, _, fragment) in _EXCERPTS.items():
        line = next(s for s in lines[key].splitlines() if fragment in s)
        lines[key] = line.lstrip("# -").replace("**", "")
    return lines


def _rank(node, source, query):
    entries = [dict(id="skill:" + name, name=words.split()[0], description="", triggers=words.split())
               for name, (_, words, _) in _EXCERPTS.items() if words]
    driver = """
const [entries, query] = JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const hits = searchRetrieval(buildRetrievalIndex(entries), query);
const generic = new Set(['patterns','agents','reviewer','coding','standards','workflow']);
console.log(JSON.stringify(hits.filter(h=>h.anchorTerms.some(t=>!generic.has(t))).map(h=>h.id.slice(6))));
"""
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR") if k in os.environ}
    result = subprocess.run([node, "-e", source + driver], input=json.dumps([entries, query]),
                            cwd=Path(__file__).parent, env=env, encoding="utf-8",
                            capture_output=True, timeout=5, check=True)
    hits = json.loads(result.stdout)
    if not isinstance(hits, list) or not all(h in _EXCERPTS for h in hits):
        raise ValueError("Invalid ECC ranking")
    return hits


def guidance(root, agents, policy, objective, previous=None):
    from . import ecc_install
    mode = policy.get("ecc", "auto")
    if mode not in ("auto", "required", "off"):
        raise ValueError("Invalid ECC policy")
    def fallback(reason):
        if mode == "required":
            raise RuntimeError("Required ECC unavailable: " + reason)
        return {"mode": reason, "native": "UNVERIFIED"}, {}

    if mode == "off":
        return fallback("DISABLED")
    path = ecc_install.archive()
    if not path.is_file():
        return fallback("MISSING")
    node = shutil.which("node.exe" if os.name == "nt" else "node")
    if not node or not os.path.isabs(node) or Path(node).resolve().is_relative_to(Path(root).resolve()):
        return fallback("NODE_UNAVAILABLE")
    for agent in sorted(set(agents)):
        if agent not in ("codex", "claude"):
            return fallback("UNSUPPORTED")
        requests = policy.get("capabilities", {}).get(agent, {})
        if any(spec.get("allowed") is False and name.split(":")[-1].split("@")[0] in _RESTRICTED
               for name, spec in requests.items()):
            return fallback("DENIED")
        if inventory(root, agent, ["ecc:external"])["ecc:external"] != "MISSING":
            return fallback("EXTERNAL_CONFIG")
    try:
        ecc_install.check_path(path)
        info = path.stat()
        lines = _resources(path, (info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns))
        query = objective[:4096] + " " + " ".join(policy["paths"])[:2048]
        version = Path(node).stat()
        key = hashlib.sha256(json.dumps([ecc_install.PIN["sha256"], query, node, version.st_mtime_ns,
                                         version.st_size]).encode()).hexdigest()
        if previous and previous.get("key") == key:
            hits = previous["hits"]
        else:
            hits = _rank(node, lines["ranker"], query)
        groups = {"plan": [], "dev": [], "review": []}
        for name in hits:
            stage = _EXCERPTS[name][0]
            if len(groups[stage]) < 2:
                groups[stage].append(name)
        if policy.get("batches"):
            groups["plan"].append("strategic-compact")
        groups["review"].extend(["verification-loop", "agents/code-reviewer", "commands/code-review"])
        tips = {stage: "ECC guidance: " + " | ".join(lines[name] for name in names)
                for stage, names in groups.items() if names}
        return dict(mode="ADVISORY", native="UNVERIFIED", hooks="DISABLED", revision=ecc_install.PIN["revision"],
                    key=key, hits=hits, selected=groups), tips
    except (OSError, ValueError, StopIteration, KeyError, zipfile.BadZipFile, subprocess.SubprocessError):
        return fallback("INCOMPATIBLE")
