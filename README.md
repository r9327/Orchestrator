# Agent orchestrator

**Local V1 pilot** — [Windows setup and one-command workflow](docs/windows.md) · [Validation evidence and limitations](docs/README.md). The autonomous controller uses Codex and Claude Code only. V1 targets supervised local use on small lots and is not certified; see its proven scope and limits.

Configure the authorized checkout, file scope and validation commands once.
The controller uses project rules and optional [path-specific guidance](docs/configuration.md#ecc).
Optional [skill cards](docs/configuration.md#skill-cards), off by default, give targeted advice chosen by local rules.
Three [ECC checklists](docs/archive/selective-audit.md) are bundled as text for relevant reviews.
No ECC download, Node runtime, global plugin, Graphify or Doctor is required.
Keep the approved policy outside the target checkout.

```powershell
.\Orchestrator.ps1 -Install -Policy C:\Profiles\project.json
& "$HOME\.agent-orchestrator\Orchestrator.ps1" -Prompt "Fix rounding and cover edge cases"
```

Optional approved [acceptance criteria](docs/configuration.md#planning-and-acceptance-criteria)
allow two-call bounded lots with an independent audit. See the [core comparison](docs/archive/core14-audit.md)
and [native certification gates](docs/README.md) before deployment.

## Original MCP bridge

The legacy host-managed MCP bridge below is separate from the autonomous V1 controller. It is not required for developing this repository. For its optional host-managed workflow, use Codex, Antigravity, Claude Code, or OpenCode as the orchestrator. The active orchestrator can route bounded tasks to its peers, ask for parallel advice, and review implementation changes in a separate Git worktree.

**Website:** [aa-blinov.github.io/agent-orchestrator](https://aa-blinov.github.io/agent-orchestrator/) · [Русская версия](https://aa-blinov.github.io/agent-orchestrator/ru/)

[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

---

## Quick start

Install Python 3.12 or newer and the coding CLIs you want to use. Register the same bridge with each orchestrator you want to switch between. Run these commands from this repository directory:

```bash
codex mcp add --env AGENT_ORCHESTRATOR_HOST=codex local-agents -- python3 "$PWD/src/agent_orchestrator.py"
agy mcp add --env AGENT_ORCHESTRATOR_HOST=agy local-agents python3 "$PWD/src/agent_orchestrator.py"
claude mcp add --scope user --env AGENT_ORCHESTRATOR_HOST=claude local-agents -- python3 "$PWD/src/agent_orchestrator.py"
opencode mcp add local-agents --global --env AGENT_ORCHESTRATOR_HOST=opencode -- python3 "$PWD/src/agent_orchestrator.py"
```

## Codex plugin

This repository also contains a local Codex plugin package (`plugin.json`, `mcp.json`, and the `agent-orchestration` skill). It bundles the MCP bridge and uses the same local coding CLIs and logins already configured on the computer. Python 3 and the peer CLIs must be installed locally.

From this repository directory, install it through the included personal marketplace:

```bash
codex plugin marketplace add .
codex plugin add agent-orchestrator@agent-orchestrator-local
```

Start a new Codex chat after installation so it loads the plugin's skill. This is a desktop-only local plugin because it starts local programs; public-directory submission for local MCP plugins requires partner approval.

Codex currently uses a 60-second default timeout for plugin MCP tools. For long-running work, keep the plugin enabled for its skill and register the bridge as a regular MCP server with a longer timeout. Disable the plugin's bundled server to avoid duplicate tools. In `~/.codex/config.toml`:

```toml
[plugins."agent-orchestrator@agent-orchestrator-local"]
enabled = true

[plugins."agent-orchestrator@agent-orchestrator-local".mcp_servers.local-agents]
enabled = false

[mcp_servers.local-agents]
command = "python3"
args = ["/absolute/path/to/agent-orchestrator/src/agent_orchestrator.py"]
tool_timeout_sec = 26400
default_tools_approval_mode = "prompt"

[mcp_servers.local-agents.env]
AGENT_ORCHESTRATOR_HOST = "codex"
```

Restart the CLIs after registering. Whichever one you launch is the lead for that session. It can delegate bounded work or ask peers for a second opinion. The bridge removes the active lead from its own peer list to prevent recursive calls. For implementation, it creates a new branch and worktree and returns a diff; the lead reviews and integrates it.

## What it does

- **`agent_catalog`** lists available command-line agents, preferred models, and model profiles.
- **Host-managed MCP routing rule:** one lead and one implementer. The host owns the review. Add another reviewer for the legacy bridge only when risk warrants it; ask for research only when an unresolved question could change the plan. Retry only after a failed call or a concrete finding. The autonomous V1 controller instead requires an independent reviewer for every modified lot; no same-author approval is allowed.
- **Task budget:** `delegate_agent` and `consult_agents` require a stable `task_id` for one logical task and the same `session_id` for the whole chat. The bridge allows at most four agent CLI launches and three distinct peer agents per `task_id`; a parallel consultation consumes one launch per agent. Rejected calls start no agents. Start a new `task_id` for a new task in the same chat. The session ID is supplied by the lead because MCP does not provide a standard chat identifier to local servers; the bridge records it on each call but cannot authenticate it.
- **`consult_agents`** asks two or three different agents for independent read-only opinions in parallel. Use it only when comparing independent views can materially change a high-stakes or uncertain decision; it replaces a single research call.
- **`delegate_agent`** runs one agent in research mode or implementation mode. Implementation starts from the repository's current `HEAD` in a new Git worktree; optionally select a model profile. OpenCode delegates use a private server so the shared background server cannot redirect work into the lead session's project directory.
- **Machine acceptance:** for implementation mode, fix `acceptance_commands` (argv arrays, no shell) before delegating. After the agent finishes, the bridge runs them itself in the worktree root, stops at the first failure, and marks the call as an error if acceptance fails. Implementation requests without acceptance commands are rejected before creating a worktree or launching an agent. Acceptance is skipped when the agent itself failed. An `accepted` verdict requires a successful agent exit and passed acceptance checks; a lead review alone is not sufficient.
- **Outcomes:** each call's record keeps its `session_id`, profile, base commit, diff hash, acceptance status with per-command exit codes and durations (command output is returned to the lead but not stored), and the lead's verdict. After reviewing and integrating (or rejecting) a diff, the lead records it with **`record_outcome`** (`accepted`, `rejected`, or `needs_rework`); this launches no agent and consumes no budget.
- **Token usage** is recorded locally after each agent call, separately from its response, together with the outcomes above. Use `usage_report` to inspect recent tasks or calls for a `task_id`, including acceptance and verdict summaries. Pass the same `task_id` to group several agent calls into one task. Totals are per agent and requested model, never combined across agents. Missing counts are marked as unavailable; prompts and agent responses are not stored and the bridge does not estimate counts or convert them to money.
- **Review before integration.** The bridge returns the worktree path, branch, changed files, summary, diff, and the agent's response. It does not merge or push.
- **Use existing logins.** The bridge starts the installed CLIs; it does not request, read, or store provider credentials itself.

The worktree separates normal file edits from the main checkout. It is not an operating-system sandbox: each CLI retains the permissions of the current user. OpenCode's implementation command uses its automatic permission mode. Only delegate work in repositories and with prompts you trust.

For a concrete complex-task example, including an end-to-end DAG and sample MCP calls, see [the Russian workflow guide](docs/example-complex-task.ru.md). It shows how independent read-only analysis, isolated implementation, and review are intended to reduce reliance on one agent's first framing without promising to eliminate model bias.

## Screenshots

This project is a terminal service with no graphical interface. Its use is shown with the command examples above.

## Configuration

Each CLI stores its own MCP connection. The commands above record an absolute script path and select the active lead with `AGENT_ORCHESTRATOR_HOST`. Agent and model preferences are shared in `~/.config/agent-orchestrator/config.json`; the bridge reads this file when each CLI starts.

Give each agent separate `research` (complex analysis and consultation) and `implement` (making changes) models. Named profiles can override them for a particular task. If a model is missing, the CLI uses its own configured default. For example:

```json
{
  "default_profile": "balanced",
  "profiles": {
    "balanced": {"description": "Normal choices", "models": {}},
    "strong": {
      "description": "Use the stronger model for difficult tasks",
      "models": {
        "claude": "sonnet",
        "opencode": "provider/model-id"
      }
    }
  },
  "agents": {
    "claude": {
      "preferred_models": {
        "research": "opus",
        "implement": "sonnet"
      }
    }
  }
}
```

The leading agent can pass `profile: "strong"` to `delegate_agent` or `consult_agents`. Consultation and research use the `research` model; implementation uses the `implement` model. To add a CLI, add an entry under `agents` with its executable, label, mode arguments and task arguments; the example in [the configuration guide](docs/configuration.md) shows the complete entry. Commands are passed as argument arrays without a shell. Restart the leading CLI after editing the file.

Codex-specific timeout and approval settings go in `~/.codex/config.toml`:

| Setting | Value | What it does |
| --- | --- | --- |
| `tool_timeout_sec` | `26400` | Covers two hours of implementation, five one-hour checks and Git overhead. |
| `default_tools_approval_mode` | `"prompt"` | Asks before a model invokes a bridge tool. |

The bridge searches `PATH` for configured executables. Override built-in paths with `CODEX_BIN`, `CLAUDE_BIN`, `AGY_BIN`, or `OPENCODE_BIN`; custom agent `my-agent` can use `AGENT_ORCHESTRATOR_BIN_MY_AGENT`. The variable must point to an installed executable. Authentication remains in each CLI; the bridge passes a model only when one is set in the selected profile or as the agent's preference for that role.

| Bridge limit | Default | What it limits |
| --- | --- | --- |
| Task length | 20,000 characters | A single delegated prompt. |
| Consultation timeout | 7200 seconds | Each read-only agent call. |
| Implementation timeout | 7200 seconds | One implementation call. |
| Returned agent output | 18,000 characters | The tail of each CLI response. |
| Consultation agents | 3 | Maximum parallel opinions. |
| Acceptance commands | 5 commands, 32 argv entries each | Machine checks run by the bridge after implementation. |
| Acceptance timeout | 900 seconds per command | Maximum runtime of one acceptance command. |

## How it works

The active host calls the bridge over MCP (Model Context Protocol) using standard input and output. The bridge starts each provider's own CLI, so authentication stays in that CLI. Consultation runs up to three child processes concurrently. Implementation records the base commit, creates a unique branch and worktree, runs one peer there, and returns the resulting state for the lead to review. See [the architecture guide](docs/architecture.md) for the flow and limits.

## Development

The bridge uses only the Python standard library. Run the checks of the Windows CI, the only certified platform, with:

```powershell
python scripts/parallel_tests.py
python -m compileall -q src scripts
.\scripts\test-launcher.ps1
```

`python -m unittest discover -s tests -v` runs the same tests one after the other.

## License

[MIT](LICENSE), © Alexander Blinov.

### Host policy for implementation

Set `ORCHESTRATOR_POLICY` in the trusted MCP host environment before starting the bridge.
Example value (use the real absolute repository path and executable on your system)

```json
{"repo":"/home/user/project","branch":"work/ticket","commands":[["python","-m","unittest","discover"]]}
```

The request must match every command in order. Start on a clean, named branch
under work/, feature/, fix/ or roadmap/. A repository-wide OS lock covers all
linked worktrees during development and checks. The bridge stages changes only
in its isolated checkout, then compares Git tree IDs before and after validation.
Inspect the full staged diff with `git diff --cached --binary HEAD` there.
The MCP tool neither applies nor pushes changes to the source checkout.
Changes to protected test paths, common credentials and generated files are
refused. These filename checks cannot detect arbitrary secrets or prove test
quality. Run trusted projects only. Worktrees do not sandbox local commands.
