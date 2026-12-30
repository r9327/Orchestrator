"""Operator settings and host policy: agents, models, limits. Reads files and environment, starts nothing."""
import copy
import json
import os
import re
import shutil
from urllib.parse import unquote

HOME = os.path.realpath(os.path.expanduser("~"))
ACCEPTANCE_TIMEOUT = 900
WORK_BRANCHES = ("feature/", "fix/", "roadmap/", "work/")
MAX_ACCEPTANCE_COMMANDS = 5
MAX_ACCEPTANCE_ARGV = 32
DEFAULT_MAX_SESSION_CALLS = 4
CALLS_PER_LOT = 3  # A development, its review, and room for a separate plan or for one correction every two lots.
DEFAULT_MAX_SESSION_PEERS = 3

CODEX_RULES = 1024 * 1024  # Codex cuts the project rules after 32 KiB, or a personal limit: no rule may be cut.
# Optional extensions stay installed, but a delegated call does not load them. The personal
# settings are never written. Override "args" in config.json to load more.
# {personal_mcp_off} turns off each MCP server of the personal and repository Codex settings for this call only.
# Claude reads the settings of the repository for its rules: a hook or a key program written there must not start.
CODEX_MINIMAL = [part for setting in (
    "agents.enabled=false", "skills.include_instructions=false", "skills.bundled.enabled=false",
    "features.plugins=false", "features.apps=false", "features.memories=false", "features.hooks=false",
    "features.image_generation=false", "features.goals=false", "features.fast_mode=false",
    'service_tier="default"', "project_doc_max_bytes=%d" % CODEX_RULES) for part in ("-c", setting)] + ["{personal_mcp_off}"]
# Claude sends the definition of every tool again at each step. These ones cover a delegated work: the others (workflows,
# schedules, messages, web) were 59 % of what a call sends before any work. scripts/base_context.py measures it.
CLAUDE_TOOLS = "--tools=Bash,PowerShell,Read,Edit,Write,Glob,Grep,NotebookEdit"
CLAUDE_MINIMAL = [CLAUDE_TOOLS, "--strict-mcp-config", "--setting-sources", "project,local", "--disable-slash-commands", "--no-chrome",
                  "--settings", '{"fastMode":false,"enableArtifact":false,"autoMemoryEnabled":false,"disableAllHooks":true,"apiKeyHelper":""}',
                  "--disallowedTools", "Agent"]
MAX_TURNS = ["--max-turns", "80"]  # Far above a normal lot. The session is kept. Codex has no such option.
EFFORTS = ("low", "medium", "high", "xhigh", "max")
FREE_EFFORTS = ("low", "medium")  # A higher one needs "efforts" in the trusted policy.

# Preferences, not verified capabilities: the first usable choice of a phase wins, in this order.
ECONOMICAL = {
    "description": "Least costly adequate model and effort for each phase",
    "phases": {
        "plan": {"codex": [["gpt-6.2-sol", "medium"]], "claude": [["sonnet", "medium"]]},
        "implement": {"codex": [["gpt-6.2-sol", "medium"]], "claude": [["sonnet", "medium"]]},
        "complex": {"codex": [["gpt-6.2-sol", "medium"]], "claude": [["opus", "medium"]]},
        "correction": {"codex": [["gpt-6.2-sol", "low"]], "claude": [["sonnet", "low"]]},
        "escalation": {"codex": [["gpt-6.2-sol", "medium"]], "claude": [["opus", "medium"]]},
        "audit": {"codex": [["gpt-6.2-sol", "medium"]], "claude": [["sonnet", "medium"]]},
        "light_audit": {"codex": [["gpt-6.2-sol", "low"], ["gpt-6.2-sol", "medium"]], "claude": [["sonnet", "low"], ["sonnet", "medium"]]},
        "critical_audit": {"codex": [["gpt-6.3-astra", "low"], ["gpt-6.2-sol", "high"]], "claude": [["opus", "medium"]]},
    },
}

DEFAULT_AGENTS = {
    "codex": {
        "env": "CODEX_BIN", "command": "codex", "label": "Codex CLI",
        "model_args": ["--model", "{model}"], "effort_args": ["-c", 'model_reasoning_effort="{effort}"'],
        "args": {
            "research": ["exec", "--ephemeral", "--sandbox", "read-only", "--skip-git-repo-check", *CODEX_MINIMAL, "--json"],
            "implement": ["exec", "--ephemeral", "--sandbox", "workspace-write", "--skip-git-repo-check", *CODEX_MINIMAL, "--json"],
        },
        "task_args": {"research": ["--", "{task}"], "implement": ["--", "{task}"]},
    },
    "agy": {
        "env": "AGY_BIN", "command": "agy", "label": "Antigravity CLI",
        "model_args": ["--model", "{model}"],
        "args": {
            "research": ["--mode", "plan", "--output-format", "json"],
            "implement": ["--mode", "accept-edits", "--output-format", "json"],
        },
        "task_args": {"research": ["--print={task}"], "implement": ["--print={task}"]},
    },
    "claude": {
        "env": "CLAUDE_BIN", "command": "claude", "label": "Claude Code",
        "model_args": ["--model", "{model}"], "effort_args": ["--effort", "{effort}"],
        "args": {
            "research": [*CLAUDE_MINIMAL, "--permission-mode", "plan", "--print", "--output-format", "stream-json", "--verbose", *MAX_TURNS],
            "implement": [*CLAUDE_MINIMAL, "--permission-mode", "acceptEdits", "--print", "--output-format", "stream-json", "--verbose", *MAX_TURNS],
        },
        "task_args": {"research": ["--", "{task}"], "implement": ["--", "{task}"]},
    },
    "opencode": {
        "env": "OPENCODE_BIN", "command": "opencode", "label": "OpenCode",
        "model_args": ["--model", "{model}"],
        "args": {
            # The shared OpenCode server can keep the project root from the
            # lead session and ignore subprocess cwd. A private server makes
            # each delegated call honor its isolated worktree.
            "research": ["run", "--standalone", "--format", "json", "--agent", "plan"],
            "implement": ["run", "--standalone", "--format", "json", "--agent", "build", "--auto"],
        },
        "task_args": {"research": ["--", "{task}"], "implement": ["--", "{task}"]},
    },
}

CONFIG_ROOT = os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config")
CONFIG_PATH = os.path.join(CONFIG_ROOT, "agent-orchestrator", "config.json")
DATA_ROOT = os.environ.get("XDG_DATA_HOME") or os.path.join(HOME, ".local", "share")

FOLDERS = {"codex": ("CODEX_HOME", ".codex"), "claude": ("CLAUDE_CONFIG_DIR", ".claude")}


def profile_folder(agent, env=None):
    """The personal folder that this CLI reads: the same one for its settings, its quota and its launch."""
    variable, default = FOLDERS[agent]
    return os.path.realpath(os.path.expanduser((os.environ if env is None else env).get(variable) or os.path.join("~", default)))


# Variables that can make a CLI pay, or answer from another service than the subscription.
BILLING = ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN",
           "OPENAI_BASE_URL", "ANTHROPIC_BASE_URL", "CODEX_API_KEY", "OPENAI_API_BASE",
           "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY",
           "CLAUDE_CODE_OAUTH_TOKEN")
SECRET = re.compile(r"(?:TOKEN|SECRETS?|PASSWORD|PASSWD|PASSPHRASE|CREDENTIALS?|KEY|_PASS|_PWD|_PAT"
                    r"|_AUTH(?!_SOCK)|CONNECTION_?STRINGS?|WEBHOOK)\d*(?:_|$)", re.IGNORECASE)  # The socket of ssh-agent is no secret.
# An address with a password. The one of a proxy stays: the provider program could not connect without it.
SECRET_ADDRESS = re.compile(r"\w://[^/\s@]*:[^/\s@]+@")


def clean_environment():
    """The environment of every provider program: no secret, nor any key that could pay, even for another provider."""
    return {name: value for name, value in os.environ.items() if name not in BILLING and not SECRET.search(name)
            and (name.upper().endswith("_PROXY") or not SECRET_ADDRESS.search(value))}


def masked(output):
    """What an approved check said, without the exact secrets of its environment: a provider will read it.

    A value under 8 characters stays: hiding every "test" or "1" would make the output unreadable.
    """
    kept, hidden = clean_environment(), {}
    for name, value in os.environ.items():
        users = re.findall(r"://([^/\s]*)@", value)  # A token or name:password, up to the last @. A list of addresses has several.
        secrets = [*users, *(user.partition(":")[2] for user in users)]
        if name not in kept or SECRET_ADDRESS.search(value):  # An agent needs its proxy, not to read its password.
            secrets.append(value)
        # A key has several lines, whose ends change when a program prints them.
        hidden.update({form: name for secret in secrets for form in (secret, unquote(secret), *secret.splitlines()) if len(form) >= 8})
    for secret in sorted(hidden, key=len, reverse=True):
        output = output.replace(secret, "[%s]" % hidden[secret])
    return output


def _texts(value):
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def agent_spec(name, override, spec):
    """Merge the operator's settings of one CLI into its defaults, and refuse an unusable result."""
    for key, value in override.items():
        if key in ("args", "task_args") and isinstance(value, dict):
            spec.setdefault(key, {}).update(value)
        elif key != "enabled":
            spec[key] = value
    for key in ("command", "label", "args", "task_args"):
        if key not in spec:
            raise ValueError("agent {!r} needs {!r} in config".format(name, key))
    preferred = spec.get("preferred_models", {})
    problems = (
        (not isinstance(spec["command"], str) or not spec["command"].strip(), "command must be a non-empty string"),
        (not isinstance(spec.get("env", ""), str), "env must be a string"),
        (not all(_texts(spec[key].get(mode)) for key in ("args", "task_args") for mode in ("research", "implement")),
         "needs args and task_args for research and implement modes"),
        (not isinstance(spec.get("preferred_model", ""), str), "preferred_model must be a string"),
        (not isinstance(preferred, dict) or set(preferred) - {"research", "implement"},
         "preferred_models may contain research and implement only"),
        (isinstance(preferred, dict) and not _texts(list(preferred.values())), "preferred_models must contain strings"),
        (not _texts(spec.get("model_args", [])), "model_args must be a list of strings"),
        (not _texts(spec.get("effort_args", [])), "effort_args must be a list of strings"),
        ((spec.get("preferred_model") or isinstance(preferred, dict) and any(preferred.values()))
         and not spec.get("model_args"), "needs model_args to use preferred models"),
        (not isinstance(spec["label"], str), "label must be a string"),
        (spec.get("parser", "plain") not in ("codex", "claude", "agy", "opencode", "plain"),
         "parser must be one of codex, claude, agy, opencode, plain"))
    for wrong, message in problems:
        if wrong:
            raise ValueError("agent {!r} {}".format(name, message))
    return spec


def user_file(path):
    """The settings of the user. None is needed for an ordinary run."""
    if not os.path.isfile(path):
        return {}
    with open(path, "r", encoding="utf-8") as source:
        user = json.load(source)
    if not isinstance(user, dict):
        raise ValueError("{} must contain a JSON object".format(path))
    return user


def load_config(user):
    """The agents, the profiles and the limits of these user settings, checked."""
    for key in ("agents", "profiles"):
        if not isinstance(user.get(key, {}), dict):
            raise ValueError("config {!r} must be an object".format(key))
    limits = []
    for key, older, default in (("max_task_calls", "max_session_calls", None),
                                ("max_task_peers", "max_session_peers", DEFAULT_MAX_SESSION_PEERS)):
        limits.append(user.get(key, user.get(older, default)))
        if (key in user or older in user) and (type(limits[-1]) is not int or limits[-1] < 1):
            raise ValueError("config {!r} must be a positive integer".format(older))
    agents = copy.deepcopy(DEFAULT_AGENTS)
    for name, override in user.get("agents", {}).items():
        if not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", name):
            raise ValueError("invalid agent name {!r}; use lowercase letters, numbers, '_' or '-'".format(name))
        if not isinstance(override, dict):
            raise ValueError("agent {!r} settings must be an object".format(name))
        if override.get("enabled", True) is False:
            agents.pop(name, None)
        else:
            agents[name] = agent_spec(name, override, agents.get(name, {}))
    profiles = {"native": {"description": "Use each CLI's configured default model", "models": {}},
                "economical": ECONOMICAL, **user.get("profiles", {})}
    for name, profile in profiles.items():
        if not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", name):
            raise ValueError("profile names must use lowercase letters, numbers, '_' or '-'")
        if not isinstance(profile, dict) or not isinstance(profile.get("models", {}), dict):
            raise ValueError("profile {!r} must contain a models object".format(name))
        for agent, model in profile.get("models", {}).items():
            if agent not in agents:
                raise ValueError("profile {!r} refers to unknown agents: {}".format(name, agent))
            if not isinstance(model, str):
                raise ValueError("profile {!r} model names must be strings".format(name))
            if model and not agents[agent].get("model_args"):
                raise ValueError("agent {!r} needs model_args to use a profile model".format(agent))
        check_phases(name, profile.get("phases", {}), agents)
    default = user.get("default_profile", "native")
    if default not in profiles:
        raise ValueError("default_profile must name a profile in config")
    return agents, profiles, default, *limits


def check_phases(name, phases, agents):
    """A phase lists, for each agent, its approved [model, effort] choices in order of preference."""
    if not isinstance(phases, dict) or set(phases) - set(ECONOMICAL["phases"]):
        raise ValueError("profile {!r} phases must be among: {}".format(name, ", ".join(ECONOMICAL["phases"])))
    for phase, choices in phases.items():
        for agent, options in choices.items() if isinstance(choices, dict) else [(None, None)]:
            if name == "economical" and agent not in agents:
                continue  # A disabled built-in agent.
            if agent not in agents or not isinstance(options, list) or not options or not all(
                    isinstance(option, list) and len(option) == 2 and isinstance(option[0], str)
                    and option[1] in ("", *EFFORTS) for option in options):
                raise ValueError("profile {!r} phase {!r} must map known agents to lists of [model, effort]".format(name, phase))
            spec = agents[agent]
            if any(model and not spec.get("model_args") or effort and not spec.get("effort_args") for model, effort in options):
                raise ValueError("agent {!r} needs model_args and effort_args for phase {!r}".format(agent, phase))


def load_tools(user):
    """Optional local tools of the user: false turns one off, a text gives its path. The others come from the PATH."""
    tools = user.get("tools", {})
    if not isinstance(tools, dict) or not all(isinstance(value, (bool, str)) and value != "" for value in tools.values()):
        raise ValueError("config 'tools' must map tool names to true, false or a path")
    return tools


AGENTS, PROFILES, DEFAULT_PROFILE, MAX_SESSION_AGENT_CALLS, MAX_SESSION_PEERS = load_config(USER := user_file(CONFIG_PATH))
TOOLS = load_tools(USER)

# The host that loaded this MCP server is the orchestrator. Excluding it avoids
# recursive calls while leaving every other installed CLI available.
ORCHESTRATOR = os.environ.get("AGENT_ORCHESTRATOR_HOST", "generic").strip().lower() or "generic"


def available_agents():
    return {name: spec for name, spec in AGENTS.items() if name != ORCHESTRATOR}


def agent_binary(agent):
    """Find a CLI from its override, else from the current PATH."""
    spec = AGENTS[agent]
    env_name = spec.get("env", "AGENT_ORCHESTRATOR_BIN_" + agent.upper().replace("-", "_"))
    binary = os.environ.get(env_name) or (spec["command"] if os.path.isfile(spec["command"]) else shutil.which(spec["command"]))
    if not binary or not os.path.isfile(binary):
        raise RuntimeError("{} CLI not found; install it or set {}".format(agent, env_name))
    return binary


def agent_model(agent, profile=None, mode=None):
    profile = profile or DEFAULT_PROFILE
    if profile not in PROFILES:
        raise ValueError("unknown model profile: {}".format(profile))
    return (PROFILES[profile].get("models", {}).get(agent)
            or AGENTS[agent].get("preferred_models", {}).get(mode, "")
            or AGENTS[agent].get("preferred_model", ""))


def trusted_policy():
    """The frozen host policy, or an empty one for a direct research call."""
    return json.loads(os.environ.get("ORCHESTRATOR_POLICY") or "{}")


def call_limit():
    """The calls that one task can make. The limit of the user is never changed. Without any, it follows the number of lots."""
    lots = trusted_policy().get("batches")
    return MAX_SESSION_AGENT_CALLS or max(DEFAULT_MAX_SESSION_CALLS, CALLS_PER_LOT * len(lots if isinstance(lots, list) else ()))


def approved_commands(policy):
    return policy.get("commands", []) + [check["argv"] for check in policy.get("checks", [])]


def model_options(agent, profile=None, mode=None, phase=None):
    """Approved (model, effort) choices of one phase, best first. The policy must authorize a high effort."""
    phases = PROFILES.get(profile or DEFAULT_PROFILE, {}).get("phases", {})
    phase = phase or ("plan" if mode == "research" else mode)
    options = phases.get(phase, {}).get(agent)
    if not options:
        return [(agent_model(agent, profile, mode), "")]
    allowed = trusted_policy().get("efforts", FREE_EFFORTS)
    usable = [(model, effort) for model, effort in options if not effort or effort in allowed]
    if not usable:
        raise ValueError("Phase {} of {} needs effort {}, which \"efforts\" does not authorize. No agents were started.".format(
            phase, agent, options[0][1]))
    return usable


def work_profile(policy):
    """The approved profile, else the operator's own preferences, else the economical one."""
    own = DEFAULT_PROFILE != "native" or any(
        spec.get("preferred_model") or spec.get("preferred_models") for spec in AGENTS.values())
    return policy.get("profile") or (DEFAULT_PROFILE if own else "economical")


def validate_acceptance(value):
    """Check the approved commands: a list of argv arrays, without a shell.

    The host fixes them before it delegates, and the engine runs them: nobody can replace a check after reading the
    diff. An array leaves no shell metacharacter to interpret, and means the same on every system.
    """
    if value is None:
        return []
    if not isinstance(value, list) or not value or len(value) > MAX_ACCEPTANCE_COMMANDS:
        raise ValueError("acceptance_commands must be a list of at most {} commands".format(MAX_ACCEPTANCE_COMMANDS))
    commands = []
    for command in value:
        if (not isinstance(command, (list, tuple)) or not command or len(command) > MAX_ACCEPTANCE_ARGV
                or any(not isinstance(part, str) or not part or len(part) > 500 for part in command)):
            raise ValueError("each acceptance command must be an argv list of 1-{} non-empty strings".format(MAX_ACCEPTANCE_ARGV))
        commands.append(list(command))
    return commands


def validate_acceptance_timeout(value):
    if value is None:
        return ACCEPTANCE_TIMEOUT
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 3600:
        raise ValueError("acceptance_timeout must be an integer from 1 to 3600")
    return value
