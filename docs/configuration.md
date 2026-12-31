# Configuration

The bridge reads `~/.config/agent-orchestrator/config.json` at startup. Set `XDG_CONFIG_HOME` to use a different configuration directory. The file is shared by all orchestrator hosts on this machine.

## Model preferences

Give each agent a separate model for `research` (complex analysis and consultation) and `implement` (making changes). Define named profiles for exceptions, then pass the profile name to `delegate_agent` or `consult_agents` when needed:

```json
{
  "default_profile": "balanced",
  "profiles": {
    "balanced": {
      "description": "Use each agent's preferred model",
      "models": {}
    },
    "strong": {
      "description": "Use selected models for harder tasks",
      "models": {
        "agy": "MODEL_SLUG_FROM_AGY",
        "claude": "sonnet",
        "opencode": "provider/model-id"
      }
    }
  },
  "agents": {
    "claude": {"preferred_models": {"research": "opus", "implement": "sonnet"}},
    "opencode": {"preferred_models": {"research": "provider/strong-model", "implement": "provider/fast-model"}}
  }
}
```

Replace the example identifiers with models available in the corresponding CLI. A model in the selected profile takes precedence over the role-specific `preferred_models`; the legacy `preferred_model` is a fallback for both roles. If neither is set, the bridge leaves model selection to the CLI. Codex CLI, Antigravity, and Claude Code accept their model identifier with `--model`; OpenCode uses its provider-qualified model identifier. Codex runs research in read-only mode and implementation with workspace-write access. See the [Codex CLI reference](https://developers.openai.com/codex/cli/reference), [Antigravity CLI guide](https://antigravity.google/docs/cli/headless/), [Claude Code CLI reference](https://docs.anthropic.com/en/docs/claude-code/cli-usage), and [OpenCode model guide](https://opencode.ai/docs/models/).

The bridge requests structured output from each CLI and stores the input, output, cache, and reasoning token counts the CLI reports in `~/.local/share/agent-orchestrator/usage.sqlite3` (or `$XDG_DATA_HOME/agent-orchestrator/usage.sqlite3`). It stores call metadata and counters, not prompts or responses. Use the `usage_report` tool to review recent task totals or details for a `task_id`. Reuse a `task_id` across calls to group them. Totals are per agent and requested model: the report never adds counters across different agents or models, because providers account for cache and reasoning tokens differently. Each counter shows its sum and coverage as `(calls reporting it / calls)`; a missing count (`unavailable`) is not treated as zero, while a reported zero is. Cache counters retain the provider's own categories; the report does not infer a shared relationship between cached and ordinary input. The bridge does not estimate counts or money.

### Models and effort by phase

A profile can also hold `phases`. Each phase lists, for each agent, its approved `[model, effort]` choices in order of preference:

```json
{"profiles": {"mine": {"phases": {
  "implement": {"claude": [["sonnet", "medium"]], "codex": [["gpt-6.2-sol", "medium"]]},
  "audit": {"codex": [["gpt-6.2-sol", "medium"]], "claude": [["sonnet", "medium"]]}
}}}}
```

The phases are `plan`, `implement`, `complex`, `correction`, `escalation`, `audit`, `light_audit` and `critical_audit`. The built-in `economical` profile fills them with low and medium efforts. The controller uses it unless the policy sets `profile`, or `config.json` sets a default profile other than `native` or any preferred model. Direct MCP calls keep the default profile.

These fields of the trusted policy control the choice. No model classifies the work:

| Field | Effect |
| --- | --- |
| `profile` | Name of the profile to use |
| `complex` | `true` uses the `complex` phase and a separate plan |
| `critical` | `true` uses the `critical_audit` phase |
| `light_audit` | `true` lets the `light_audit` phase, low effort first, review a small ordinary change. `false` by default: it found the planted defect in one real trial, which does not prove its general quality |
| `escalate` | `true` allows one stronger attempt when a correction leaves the same failure. The task then stops with an explanation. All refused audits count as one failure |
| `efforts` | Allowed efforts, `["low", "medium"]` by default. Add `"high"` or more to permit it |

A choice is skipped only when its model is refused or out of quota. If no approved choice remains, the call does not start. A refused model is tried again after 24 hours. `CLAUDE_CODE_EFFORT_LEVEL` is removed from calls with an approved effort, because it would replace it. `usage_report` shows the requested effort, and the observed model when the CLI reports it. No CLI confirms the applied effort, so it is shown as unknown.

### Minimal CLI profiles

Delegated Codex and Claude calls do not load optional extensions. Repository rules and the tools that read, edit and test remain. Your personal settings are never changed. Codex receives `-c` settings that turn off plugins, apps, skills, hooks, memories and sub-agents. Claude receives `--tools` with only the tools that read, edit, search and run commands, `--strict-mcp-config`, `--setting-sources project,local`, `--disable-slash-commands`, `--disallowedTools Agent` and settings that turn off every hook and `apiKeyHelper`: a program that the repository declares does not start with an agent. The definitions of the other Claude tools were 59 % of what each step sends before any work: `python scripts/base_context.py` measures it without any AI. To load something again, a web tool for example, set the complete `args` lists of that agent in `config.json`.

A Claude call stops after 80 turns (`--max-turns`). Codex has no such option. For both, the same action that fails six times without any file change stops the call. A stop is named, keeps the session and the worktree, and never restarts a call by itself.

An agent does not receive the variables of the host that hold a billing setting or whose name holds a word such as TOKEN, SECRET, PASSWORD, CREDENTIALS, KEY, PASS or PAT, nor one whose value is an address with a password, such as `DATABASE_URL`. A proxy keeps its address, since the CLI needs it to connect. A secret under another name is not recognized. The approved checks keep the whole environment, and the exact values of these variables, from 8 characters, are masked in what they print before a provider reads it. On Windows, a Codex development is refused before the call when its sandbox cannot start a process.

MCP servers written in your personal Codex `config.toml`, and those of a repository's own `.codex/config.toml`, are turned off by name for each call. If a project is marked `untrusted` in your Codex settings, Codex ignores its `AGENTS.md`: the engine then sends the rules itself, for a consultation as well as for a development or a review. The other projects are not affected.

A Claude call is stopped when a model other than the approved one answers. Codex does not report which model answered, so a substitution cannot be detected there.

The bridge includes `native` and `economical` profiles when no configuration file exists. If the file exists, its `default_profile` must name one of the configured profiles. An omitted `profile` uses this default.

Each `delegate_agent` and `consult_agents` call requires a `task_id` and a `session_id`. Reuse one `task_id` across all calls for the same task, and create a new `task_id` when moving to a new task in the same chat; reuse `session_id` for the chat. By default, the bridge atomically allows at most four launched agent calls, or three per batch of the policy when that is more, and three distinct peer agents per `task_id` (configurable via top-level `max_task_calls`/`max_task_peers` or `max_session_calls`/`max_session_peers` integers in `config.json`). A limit that you set is never changed. A consultation with two agents uses two call slots. `usage_report` accepts `task_id` to inspect usage and the remaining budget for that task. This is a hard limit per supplied identifier; it cannot authenticate that an identifier corresponds to a particular task.

## MCP call timeout

The maximum runtime for each consultation or implementation agent call is 7200 seconds. Set the host's MCP tool timeout to at least 7200 seconds as well; otherwise the host may stop waiting before the bridge returns. Configure the per-server timeout in each client:

| Client | Configuration |
| --- | --- |
| Codex | `~/.codex/config.toml`: `[mcp_servers.local-agents]` → `tool_timeout_sec = 26400` |
| Antigravity | `~/.gemini/config/mcp_config.json`: `mcpServers.local-agents.timeoutSeconds = 26400` |
| Claude Code | `~/.claude.json`: `mcpServers.local-agents.timeout = 26400000` (milliseconds) |
| OpenCode | `~/.config/opencode/opencode.jsonc`: `mcp.servers.local-agents.timeout.execution = 26400000` (milliseconds) |

The Codex plugin's bundled MCP server uses the host's 60-second default. For long calls, keep its skill enabled and use the regular MCP registration with `tool_timeout_sec` above; disable the bundled server to avoid duplicate tools.

## Add a CLI agent

Add an entry under `agents`. The bridge builds a subprocess argument list directly; it does not run the configured command through a shell.

```json
{
  "agents": {
    "my-agent": {
      "command": "my-agent",
      "label": "My coding agent",
      "preferred_model": "model-name",
      "preferred_models": {
        "research": "reasoning-model",
        "implement": "coding-model"
      },
      "model_args": ["--model", "{model}"],
      "args": {
        "research": ["--plan"],
        "implement": ["--accept-edits"]
      },
      "task_args": {
        "research": ["--prompt", "{task}"],
        "implement": ["--prompt", "{task}"]
      }
    }
  }
}
```

Required fields are `command`, `label`, `args`, and `task_args`. Both modes are required. `model_args` is optional and is added only when a model is configured, and so is `effort_args` for the effort of a phase, with the placeholder `{effort}`. Optional `parser` (`codex`, `claude`, `agy`, `opencode`, or `plain`) reuses structured output and token-usage parsing from a built-in CLI. Supported placeholders are `{task}`, `{model}`, `{agent}`, and `{mode}`. Each array item becomes one command-line argument, so spaces in a task stay within its argument. To disable a built-in agent without removing its settings, set `"enabled": false`.

For a custom agent named `my-agent`, set `AGENT_ORCHESTRATOR_BIN_MY_AGENT` in the MCP server environment to override its executable path. Built-in path overrides are `CODEX_BIN`, `CLAUDE_BIN`, `AGY_BIN`, and `OPENCODE_BIN`.

After changing the file, restart the host application so it reloads the agent list and profile choices in the MCP tool schemas.

## Windows native

Install Python 3.12 and Git for Windows. Register the absolute path of python.exe
as the MCP command and the absolute path of src/agent_orchestrator.py as its
single argument. Use the regular registration above. Set CODEX_BIN and CLAUDE_BIN
to absolute native executable paths if necessary. Shell wrappers (.cmd, .bat,
.ps1) are rejected. For npm installations point to the underlying native binary
or install the native CLI. Pass each argument separately, without shell quoting.

Set ORCHESTRATOR_REPO in the host environment to one absolute repository or
worktree root outside the home directory. Paths are resolved before comparison.
This grants access to that tree in addition to the home directory.
The Windows supervisor requires permission to create a nested Job Object.
Failure to join the job prevents execution. Git output above 2 MiB is rejected.
Run python -m unittest discover -s tests from the project directory.
Authenticated Windows Codex and Claude smoke tests are NOT_RUN.

## Task recovery

Reuse the same task_id, session_id, repository and policy when asking for a
correction. The bridge retains the isolated checkout and resumes a native CLI
session only when its structured response supplied an identifier. A missing
session error clears that identifier for the next attempt. An agent switch
starts a fresh conversation in the same checkout. The answer of a provider is saved as soon as its process ends,
before its quota is read, and a resume uses it without a new call. Only a stop while the provider
still runs, or in the instant before that save, loses an answer. Three consecutive failures
with the same tree and exit codes block further attempts. The original task
budget applies across restarts. Changed base commits require manual review.

The progress table in the usage database holds phase, Git references, native
session ID, policy and objective fingerprints. Supply the objective again after
restart. No raw prompt is needed in this table. Cached success requires unchanged
task, tree, validation settings, environment, executable metadata and inputs
outside Git. See [Inputs outside Git](#inputs-outside-git).

Host functions progress(task_id), finish_task(root, task_id, "abandon") and
cleanup_task(root, task_id) inspect, preserve or remove temporary checkouts.
Cleanup requires a clean worktree and a matching committed source tree.
An interrupted integration can be retried with finish_task(root, task_id,
"integrate") under the original policy. It stages the validated tree only. If Git was
killed while it wrote the files, the retry completes them, unless one of them holds
something else than its old or its new content: it then names the file and changes nothing.
A killed Git can also leave `.git/index.lock`. Orchestrator never removes it, since another
Git could own it. Check that no Git runs, delete it, then retry.

## Subscription routing

Use subscription-only accounts. Disable Claude extra usage and Codex
automatic reload, and confirm the accounts cannot spend overflow credits.
Set `ORCHESTRATOR_CLAUDE_EXTRA_USAGE_DISABLED=1` and
`ORCHESTRATOR_CODEX_EXTRA_USAGE_DISABLED=1` in the trusted host only after
checking those settings. These flags are operator assertions. API keys,
provider overrides, and observed enabled overflow or Codex credit balances
block execution for the affected provider. The controller does not change
billing settings.

At routing boundaries, the controller checks authentication and reads Codex
subscription windows through the local app-server. It shares the observations
and refresh cadence in the usage database across local repositories using the
same provider profile. Distinct `CODEX_HOME` and `CLAUDE_CONFIG_DIR` paths
isolate the local state. Two profile directories logged into the same remote
subscription still use separate refresh cadences. Normal
refreshes are at least five minutes apart. An expired rejection with a known
reset allows a recheck at intervals of at least 30 seconds. Claude window data
comes from the structured stream of work already requested. Without a verified
non-generating read, Claude has no automatic account snapshot after a reset.
So when a five-hour or weekly Claude window was refused or full before its known reset, calls are
allowed again 30 seconds after that reset, one for each task that runs. If it is refused again, the new reset is awaited,
or the calls stay blocked when none is given: nothing is tried in a loop.
A window saved by a version before this rule waits for the operator, like the cases below.
After any other Claude refusal, without a known reset, received after it or about billing, open `/usage` in
Claude Code. If the window is available again, run
`--confirm-quota claude:WINDOW` with the name shown by `--status` or the
blocking message. This lifts only that window. It refuses a reset still ahead
and a window that reports paid usage, and it starts no provider.

Quota signals are decoded while the CLI runs, so a long answer cannot hide them.
Within one stream the last explicit signal of a window applies. Between streams
whose order is uncertain, the refusal applies. A provider message about a limit
that is not recognized gives `unrecognized_limit`: calls stay blocked, without a
billing claim or an invented reset. For Codex, a later account reading lifts it.
For Claude, a structured refusal of unknown type needs `--confirm-quota
claude:unrecognized` after checking `/usage`. An unknown text error alone blocks
for five minutes.

If the Codex account cannot be read, or if Codex does not name it, the controller cannot tell included usage
from paid credits. Codex becomes `unverified` and stays unavailable until a
reading succeeds. Reads are retried at intervals of at least 30 seconds. A
Claude window reported as allowed with a full counter also blocks calls until
its reset. Claude billing remains based on the operator assertion and the
events of earlier calls, because no reading is available before the first one.

Every provider that changed any batch of the delivery is excluded from
its audit, and a second provider cannot continue the work of the first. The policy
cannot turn this off: `"independent": false` is refused. Lots
saved before this rule have unknown provenance and need a human review. Each
audit observation must name an existing file or an executed check. This checks
the reference, not the truth of the statement.

`--status TASK` shows windows, observation and reset dates, freshness, and the
saved routing reason. Percentages describe observed quota only. Unknown or
stale percentages cannot establish headroom. Development does not start when a
fresh window leaves the reviewer less than 5 points. Each call stores the counters
before and after it with their dates. The change is unknown, not zero, without two
fresh readings of the same window, and other sessions can contribute to it. A
Claude call that reports paid usage is stopped and Claude is blocked. A warning can change preference
while leaving the provider eligible. Routing preserves the previous worker
when fresh margins differ by less than ten percentage points. The comparison
uses the tightest applicable window, without adding quotas or estimating task
consumption. A rejected applicable window remains blocking until newer
evidence for the same scope, a verified account change, or the known reset of a Claude window as described above. Signing in again
with the same account cannot clear an unknown quota rejection.

The subscription state is local and can lag consumption from outside
Orchestrator. The evidence of each account is kept apart, under a fingerprint and
never its address. A new Codex login makes the account be read again at once. If the login status
of Claude names no account, its last refusal stays valid after a switch. Resume with the
original `--resume TASK --prompt ...` command to check current availability.
An unverifiable refusal remains paused and the saved worktree is retained.

## Local validation profiles

Add a checks array to ORCHESTRATOR_POLICY. The original commands remain mandatory.
Each check uses a unique name, a stage, literal argv, optional cwd under the
checkout, timeout in seconds (1–3600), required (default true), and needs
(names of preceding checks). A JSON check requires PASS, or READY for plan.
Selecting a check also runs the checks it needs, in the approved order. A before
check cannot need a later one: such a profile is refused before any edit.
Use an absolute virtual environment interpreter and a required before check
for its Python version and dependencies. No credentials or caches are copied.

```json
{"checks":[
  {"name":"env","stage":"before","argv":["python","-m","pip","check"]},
  {"name":"module","stage":"target","paths":["app/*"],"argv":["python","-m","unittest","tests.test_app"]},
  {"name":"suite","stage":"final","argv":["python","-m","unittest","discover","-s","tests"]}
]}
```

By default all selected and final checks run. For intermediate batches only,
targeted=true limits local checks to matching targets and always checks.
Unknown paths and dependency/config changes expand coverage. Run the final
profile before delivery. Results with supplemental commands are not cached.
Output tails are diagnostic data, never authorization. Optional missing tools
produce NOT_RUN. A required non-PASS prevents acceptance.

### Windows example

Set paths to the exact candidate files, rules to extra mandatory UTF-8 files,
and checks to the approved native commands of the project. The rules that apply to
the paths are included automatically: AGENTS.md, or AGENTS.override.md beside it,
CLAUDE.md and .claude/CLAUDE.md, at the root and in each folder. The `@file` imports of a
CLAUDE.md are followed inside the project. A missing, linked, ignored or outside import is named
to the agent, never read. No agent can change these files, their imports, `.claude` or `.codex`.
A rule of `rules` that is a link or that Git ignores is refused. Use a before check named Graphify
with an approved code-only argv. A valid graphify-out/graph.json with nodes
is required for PASS. Set refresh_graph=true for structural changes.
The generator must write the graph during its run. If it leaves an older graph
untouched, it runs once more without that graph, then the result is UNVERIFIED.
Without paths on this check, any change to the tree makes the graph stale. With
paths, only a change to a matching file, to the generator or to the graph does.
No graph tool is installed automatically. For a Python project use
["py","-3.13","-X","utf8","-m","unittest","discover","-s","tests"]
after verifying the project's interpreter and entry points. Project-specific
requirements, including Doctor where mandatory, remain in the host policy.

### Python packages installed in editable mode

An editable install points to the main checkout, so the tests of a worktree could
import the old code. Before the checks, the Python of each approved command says, with its own
options, which folders it imports from. The commands then receive a `PYTHONPATH` that starts with
the same folders in the worktree. When the root holds a pyproject.toml or a setup.py, `src` follows, or the
root if there is no `src` folder, then your own `PYTHONPATH`.

Some installs cannot be moved this way: a package installed under another name than its folder,
the strict mode of setuptools, a command with `-E` or `-I`, or another tool whose import hook names the main checkout. A module that
the work removed or renamed is refused too when Python would still find it there: a folder without
`__init__.py` is completed by the one of the main checkout. A Python that does not
say where it imports from within 20 seconds proves nothing either. The task then stops when
the checks start, and keeps the work. Install the project without `--editable` for that Python, then
resume: a completed development is only checked. The Python of a program that pip, pipx or uv installed is read in that program,
wherever it is. Launchers that hide their Python, such as `uv run`, a shell script or `make`, and a hook that
computes its folder without storing it are not recognized: name the right folder in the command itself.

### Edits hidden from Git

`git update-index --assume-unchanged` and `--skip-worktree` tell Git to ignore the edits of a file, so the
tests could read something else than what is reviewed. At the capture, Git reads the
content of every file of the worktree, whatever its mark, size or date. After that, or in your own checkout, each step refuses such a mark and names the file.
A sparse checkout uses the same mark, so it is refused as well. A file monitor is never asked.

### What cannot be delivered

A capture is refused, and the work kept, when it holds another Git repository or a new link that is absolute or
leads outside the worktree, or that goes through a Windows junction. A link that Git writes as a text file, its usual form on Windows, is followed the same way. The checks would read files that the delivery does not contain. A repository named by the environment, as in
a Git hook or alias, is ignored: only the checkout of the task is used. Objects replaced by `git replace` are not followed.

The Git configuration of the machine and of the repository is trusted, as are its hooks. A `clean` filter, such as the one of
Git LFS, records another content than the one that the checks read. After the capture, an edit that keeps the size and
the date of a file is not seen on Windows.

### Inputs outside Git

A saved validation also covers the content of the approved executables, the list of Python
packages beside an interpreter with the size and date of their records, the content of each file or folder named by an
absolute path in a command, and the ignored files of the worktree. When one of
them changes, the checks run again locally. A passed audit is kept if the tree
and the check results stay the same, so no provider call is spent. If a check, even an
optional one, gives another result once the work is integrated, nothing is committed: restore
its input, then resume. An input named in a command that changes while the checks run is not
proven either, since nobody knows which version they read. Beyond 5,000
files or 64 MiB the content is not fingerprinted. The dependencies of a tool other
than Python are not known either. In these cases the checks run again before reuse,
for the controller and for the MCP bridge. Name every other external input by an absolute path:
nothing else on the machine is inspected.

Files that Git ignores can help a test and are never delivered: the reviewer gets the first 30 names and the number of the others, except caches.
One that another program changes while a test runs is not noticed, since the normal caches of the tests change too.

### Optional tools

Installation, the `tools` setting, the `docs` requests of a policy, Ruff and Testmon: [Outils locaux facultatifs](windows.md#outils-locaux-facultatifs).

### Required capabilities

A capability marked required must be AVAILABLE for the agent that is about to
run, in its current checkout. This is verified before each plan, implementation,
review, delegation and consultation. An agent without it gets no role. The other
agent is used when the profile allows it, otherwise the task stops with the
missing name. Only `tool:` entries can be proven AVAILABLE. A configured plugin,
MCP server or skill is not a proof, so marking one as required always blocks.

## Autonomous batches

The local controller uses the same ORCHESTRATOR_POLICY. Supply exact paths,
commands and branch before starting. To reuse one profile for several objectives,
replace paths with perimeter, a list of exact files and folders ending with a
slash, such as `["src/", "setup.cfg"]`. If the objective or the batches name files
by path, only those files are authorized, even if they are only mentioned. If they
name none, the whole perimeter is authorized and never more. Keep it as narrow as
the work allows. A path outside the perimeter is refused before any call. Commands, checks, criteria and protected files never change with the
objective.

An objective can also name its subject without a path. A word that is the name of
a file (`prices` for src/prices.py), or a word written like code (`total_price`,
`TotalPrice`, `total()`), is looked up locally in the open folders. If this gives
one to three files, the request is known to be narrow: see
[Planning](#planning-and-acceptance-criteria). The rules of these files are sent
in full and the other rules of the perimeter are named, with the order to read
one before editing what it governs. If nothing or too much is found, every rule
is sent, as before. This lookup costs no call and never changes what may be
written. The dry run shows it as `located`.

The optional batches list contains ordered
instructions for one objective. The default is one batch. A paired green batch
needs two calls (development with a short plan, review), or three with a separate plan:
see [Planning](#planning-and-acceptance-criteria). Without `max_task_calls`, the limit
is three calls per batch, and at least four. Correction and retry consume that same budget.
A fresh run, or its dry run, is refused when the limit is below the calls needed
without any correction. The message gives that number, the number with one
correction and the `max_task_calls` line to write in config.json.
The planner checks capacity for the current plan, implementation and review,
and the minimum for remaining batches before it calls a provider. The same check
precedes each review, so a batch is not committed when the next ones cannot be
finished. A call that is never started uses no budget. The existing
atomic call reservations enforce the configured limit at launch. Corrective
iterations can require additional approved capacity.
The controller stores compact plans, findings and phase transitions locally.
Keep secrets out of objectives, commands, plans and diagnostics.

After a refused review, the developer gets its findings and the reviewer gets the last three
refusals, with the names of the files changed since the last one. The complete change and its evidence
are given again, or named when they are too long, and judged again: an earlier review approves nothing.

`batch_paths` gives each batch its own part of the paths, one list per batch. A batch
of one to three files then needs no separate plan.

```json
{
  "batches": ["Fix the rounding", "Fix the export"],
  "batch_paths": [["src/price.py"], ["src/export.py"]],
  "commit": true,
  "pipeline": true
}
```

`pipeline` states that these batches do not depend on each other. The developer then
writes the next batch while the other provider reviews the current one. The calls are the
same, only the waiting is shorter. The paths must not overlap and commits must be
allowed, otherwise the policy is refused. It is off by default: the gain is
measured on simulated calls only. When in doubt about a dependency, leave it off.
When an existing file of the next batch names a module of the current one, these two batches follow each other.

Two small changes that share the same checks cost one development and one review when they are one batch:
write both in it, with one criterion for each, on at most three files. They then share one commit, and one refusal holds both.

The default outcome is STAGED. commit=true permits local commits and is required
for multiple batches. The optional publish object requires url (exact origin
push URL), checks (required names) and base_sha (pinned PR base). Several
batches make one push, of the last commit. Pin head_sha only when the remote working
branch starts from another commit than the first batch. Only an
existing working branch and same-repository PR are supported. Push is normal
fast-forward only, and refused if the branch moved since it was checked. No target PR is automatically merged. GitHub CLI access
is required for CI monitoring. Only a matching SHA, base and successful checks
count. Set `ci_wait_seconds` to an integer from 0 to 3600 to configure the
polling window (default 165 seconds; 0 reads the latest result and returns).
The repository lock is released between CI checks. A pending or unreported
check can be refreshed by resuming with the same objective, policy and task
ID. The controller checks the PR and published SHA before continuing, and
resumes polling an unchanged push. A required failing job ends delivery with
`FAIL`. A subsequent corrective attempt needs a separately approved task.

## Mandatory technical audit

The controller asks for a structured read-only review
of the validated tree, original goal and local evidence. It requires separate
findings on objective, compliance, regressions, dead code, duplication,
complexity and performance. The reviewer receives the diff when it is under 12,000
characters, else the names of the changed files. When these files are small, the
diff shows them whole. Small rule and related files are sent as text too, 12,000
bytes in all: only approved rules and regular tracked files, never a link or a name
that could hold a secret. The related files that do not fit, among the first 20, are
only named. Empty items and root rules that the CLI loads itself are left out. Each test comes with the version of its
Python or Node interpreter, else UNKNOWN. The reviewer
can still open any other file. A malformed response
repeats only the audit, once per run, then blocks delivery. A negative
audit goes back to the same task for correction, validation and a fresh audit.
Its findings are saved with the verdict, so a resumed task receives them without
repeating the audit.
PASS requires each of the seven areas to name a repository file or a check that
passed, and at least one to name a changed file. An area marked NOT_RUN prevents
approval. A light review keeps the same seven areas and the same receipt. It needs
`light_audit`, at most three text files and 60 changed lines, one batch and no
publication, and it never judges a complex or critical task, a sensitive subject,
a correction, or a tree whose first review was unusable. The receipt is bound to the tree, the checks, the reviewer that was
called and its independence from every author.
The existing task budget applies. A red audit followed by a successful repair
normally requires five calls including planning. Set max_task_calls accordingly
before starting. No budget is automatically raised.

The provider that did not write the change audits it. If it is unavailable, the
validated work waits: nobody approves their own change. Only an unchanged validation receipt and tree can be reused.
SQLite retains observations. A receipt proves which evidence the reviewer
reported, not the truth of a claim or performance of an unexecuted test.

### Delivery safeguards

Set publish.base_branch (default main) and base_sha to the approved live PR base.
The remote repository must match the GitHub CLI repository and grant push access.
Missing or stale PR information blocks push. A normal fast-forward is required.
Unrelated ignored files are allowed. A conflicting ignored path is refused.
After commit, unchanged temporary worktrees are removed without force. Review
retained worktrees manually. A failed review or missing final CLI event is never
accepted. The same subscription checks apply to direct Codex and Claude calls.

## ECC

Stack-specific guidance belongs to the project profile. For example, add
these fields to the trusted policy alongside the authorized branch, exact
candidate paths and commands.

```json
{
  "rules": ["docs/contracts.md"],
  "scoped_rules": {
    "*.ts": "docs/typescript.md",
    "db/*.sql": "docs/database.md"
  },
  "ecc": "auto"
}
```

Use repository-relative files. Patterns match the authorized paths with
case-sensitive Python fnmatch semantics and forward slashes. A star can span
directories. Matching rules join the plan and developer context. All configured
rule files are protected, including inactive ones. Mandatory rules and applicable
AGENTS.md files still apply for unknown extensions. The root AGENTS.md is not sent
again to Codex, which loads it itself with a limit raised to 1 MiB. It is sent when an
AGENTS.override.md replaces it, or when your own Codex "args" do not set
`project_doc_max_bytes=1048576`. Claude always receives it. Add patterns and approved
commands for a new stack without changing Python. Do not put credentials in
rule files. There is no global dependency on a particular toolchain.

ECC is `off` by default. The `auto` mode selects standalone ECC checklists for authentication
and security, database queries or architecture by words in the objective and
authorized paths. This is a lexical hint, not a complete risk assessment.
`off` disables the lists. `required` blocks before development if no relevant
list is available and rechecks at review. This does not satisfy a requirement
for a native plugin. No remote installation, model change, automatic tool,
agent, summary or hook is involved.

Dry runs report `ecc`. Completed reviews expose `ecc_review.mode` and
`selected`. ADVISORY means verified review data. DISABLED, DENIED,
NOT_APPLICABLE or UNAVAILABLE means no checklist was sent. The seven-axis
audit and deterministic validation are always required. Do not enable
unrelated automatic services in native profiles. The launcher cannot constrain
arbitrary third-party code.

## Skill cards

`"skills": "auto"` sends short advice cards of this repository (`src/skill_cards/`) with the work that they fit: security,
diagnosis, simplification, performance, SQLite, Qt, Windows, web interface, hidden failures, limits. It is `off` by default:
a partial trial with real providers did not prove a gain. Set it for a trial on one task.

Local rules choose the cards, without any call. They are short lists of words, a hint and not an analysis. `CARDS` in
`src/skills.py` holds the exact ones, with those of `ecc` for security, this page only sums them up. Some useful cards are missed, and the work then goes on as without `skills`. The developer gets those that fit the request and its files. The reviewer
gets those that fit the request, the changed files, the changed lines and the lines shown to it that use them. SQLite and Qt
advice needs two things. The subject: a database word in the request, a database call or one of the main SQL statements in capitals in the changed lines, a Qt word, or a Python or Qt file.
The proof of the technology: the request names it, or a file named in `paths` or changed uses it. A whole folder or a file guessed
from the request proves nothing. The file is a proof even when the request is about another database. The choice is kept
for the whole lot, and for each version that is reviewed: a resume never pays a call again because a card changed. Each of them gets at most two cards, 4,000 bytes
in all, sent whole. Work whose known files are all documentation (`docs/`, Markdown, text) gets none, and neither does the planner. With several
`batches`, the developer gets cards only when `batch_paths` tells the files of each one, and only the text of the batch
chooses its cards, for both roles. The words are French and English.
Only a negation right before the word, such as "do not optimize" or "do not re-encrypt", is understood.

A card is text checked against a SHA-256 in the code. It opens no tool and no permission, and the request and the project
rules come first. A changed, linked, online-only or missing card is not sent, and the work goes on.

`ecc` and `skills` are two sources of advice for one reviewer, so a policy sets one of them at most. The security card
reads the security words of `ecc` and adds its own: it can speak where `ecc` says nothing. `ecc` itself does not change.

A dry run reports `skills` for each batch: name, version, size, reason, and the cards left out by the limit. The status
keeps the same receipt for the developer in `skills`, and for the last review in `ecc_review`, whose `role` is then
`reviewer`. With several batches, `skills_by_batch` keeps both for each of them. The sources and the decision for each card are in the [roadmap](roadmap/22-intelligent-skills.md#fiches-retenues).

## Planning and acceptance criteria

An optional trusted policy field fixes the task's acceptance contract before
development.

```json
{
  "criteria": ["Export the constant 42 and pass the approved assertion"],
  "planning": "auto"
}
```

With one to three known files, criteria, one batch, no publication and both providers ready,
auto combines brief planning and development in the worker's call. The other
provider performs the mandatory audit. Criteria are included in the exact rule
context and in the audit evidence. Empty or malformed criteria block before
provider calls.

The files are known when paths lists them, or when the objective locates them inside
an open folder. Without criteria, with a folder and no located file, with more files, several batches without `batch_paths`, `complex`
or publication, a separate planning call remains. Use planning=full for a complex or high-risk task even if
few files are involved. The route checks the approved contract and availability,
not semantic difficulty. No model is called to classify a task. Status exposes
planning as inline or separate. Corrections reuse the observed session when the
context still matches. Audit, validation, scope and budget are identical on both
routes.

If the second provider becomes unavailable after an inline worker succeeds,
the validated worktree is preserved and delivery waits for independent review.
The original developer can stay unavailable during this review. A provider call
that already started consumes its reserved slot.

Set `quota_wait_seconds` in the trusted policy to allow up to that many seconds
of automatic waiting across a run (0 by default, maximum 21600, which covers a window of five hours). A reset
farther than what is left stops the run, as a weekly one mostly does. A route must
have a verifiable retry time for its unavailable quota windows. The controller
releases the repository lock before waiting and checks provider availability
again after the deadline. If a Codex reset has passed but the last account
reading is too recent to repeat, it schedules the next reading instead of stopping. Restart with the same task ID, objective and policy
when automatic waiting is disabled, exceeds its budget or cannot establish a
retry time. A validated worktree keeps its local evidence. The review rechecks
the authorized branch, tree and validation environment before using that evidence.
