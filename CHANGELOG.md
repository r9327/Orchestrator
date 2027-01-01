# Changelog

All notable changes to Agent Orchestrator. Versions are ordered newest first.

## [Unreleased]

### Changed

- `python scripts/check.py` runs every check of the repository, the same as CI. The rules that a program can check are now lints and tests.

### Removed

- The contributor documents, the plans of finished versions and the former audits: they brought no gain to an AI that works on this repository, and cost it more tokens. `AGENTS.md` keeps six rules. The former texts stay in the history of Git.
- The skill cards `limits`, `security` and `sqlite`. In three runs with and three without, on one task each, they brought no gain; `diagnosis` did and stays. `qt`, `windows` and `web_ui` were not measured. The cards no longer read the changed lines.

## [0.5.1] - 2026-12-31

### Changed

- The developer is told which files are always refused: project rules, files named by an approved command, settings, secrets and build output. The dry run shows the approved ones in `locked_paths`.
- A policy whose approved paths are all protected, or whose `publish` lacks `checks`, `base_sha` or the address of `origin`, is refused before any call instead of after the paid ones.
- The reviewer no longer refuses a change for another operating system, or for files that another program changes at the same time, unless the request, a criterion or the repository provides for it.
- The reviewer uses the web only for a fact that its verdict depends on. The effect on the cost is not measured yet.
- An agent that sends nothing for a minute is shown on the terminal, and the longest silence is saved with the call. Nothing is stopped or launched again.
- `essai_reel.py` reads the total of tokens again before each call and stops before its ceiling (`--tokens`, `--appels`), with an estimate for each role taken from real calls. `stabiliser` runs the four tasks of #24, reads the weekly quota again before each call, and fails when a hidden check failed or the cut was not exercised.
- Codex started from its desktop app can run commands again: its Windows sandbox no longer inherits a setting that only the app can use. Any sandbox that cannot start now stops the task before the call, not only a program refused by Windows.
- Seven skill cards instead of ten. `limits` now also covers failures and `diagnosis` covers slowness, for the developer only. The reviewer no longer gets a card for an `except` or a `catch`.

### Removed

- The cards `failures`, `performance` and `simplification`. The common instructions already ask for the smallest complete change, without duplicates, with callers and tests updated.

## [0.5.0] - 2026-12-31

Orchestrator is now a command that drives Claude Code and Codex by itself. The MCP bridge is gone. To upgrade, run
`Orchestrator.ps1 -Install` from the new copy: the policy, the settings and the saved tasks are kept.

### Added

- `--version` and `-Version` show this number.
- Added `skills`: at most two short advice cards for the developer and the reviewer of a lot, chosen by local rules without any call. Off by default: no gain is proven yet with real providers.
- The reviewer of a correction gets the earlier refusals and the names of the files changed since, with the complete change. The developer knows from the first call what a reviewer refuses.
- Added `native_evidence.py --toutes` (cost of an accepted lot for each developer, findings of refused reviews) and `base_context.py` (what each CLI sends before any work, without AI).
- Added `batch_paths` and `pipeline`: an independent batch can be written while the other provider reviews the previous one, with the same calls. Off by default.
- Agents receive the rules of CLAUDE.md, AGENTS.override.md and their imports inside the project. No agent can change them, nor `.claude` and `.codex`.
- Each stop has a name: turn limit, repeated failures without progress, Codex sandbox that cannot start, empty change with the refused actions.
- Added local cost records per run and activity per call, a cost report with recommendations computed without AI (`native_evidence.py ID --bilan`), an opt-in `light_audit` phase, and a four-strategy comparison in `essai_reel.py comparer`.
- Added `acceptance_commands` and `acceptance_timeout` to implementation delegation. The engine runs the fixed argv commands itself in the worktree after the agent finishes, stops at the first failure, and marks the call as an error when acceptance fails.
- The usage ledger now stores `session_id`, profile, base commit, diff hash, acceptance status with per-command exit codes and durations, and verdicts alongside token counters. Existing databases gain the columns by migration; prompts, responses, and acceptance output are still not stored.

- An existing test can be edited when `paths` names it exactly. The developer and the dry run (`existing_tests`) are told which ones, and the reviewer must check that no check was removed or weakened. All the others stay locked, and none can be deleted or renamed.

### Removed

- The `ecc` option and its three lists. The skill cards hold their advice, with `"skills": "auto"`. `"ecc": "off"` is accepted, another value is refused.
- The MCP bridge of the original project, its plugin, its site and its skills: `cli.py` and the Windows launcher are the only entry points. Its history stays in Git, its license in `LICENSE`.
- Antigravity, OpenCode and custom agents. Only Claude Code and Codex are called. An entry for another agent in `config.json` is refused with its name, unless it is disabled.
- `--confirm-quota` and the two variables about paid usage. Nothing about quota waits for a person any more.

### Changed

- Any sign of a paid usage, of credits or of an account that allows them stops the running call of Claude or Codex, and its answer is refused.
- A `parser` setting that names another format is refused: the answer of an agent is always read in the format of its CLI.
- The README and the guides are in French, with one guide for the daily use.
- A refusal without a reset date is tried again once per hour, by one task of the computer at a time. `quota_wait_seconds` is six hours by default.
- Claude calls declare only the tools that a delegated work uses: 59 % less text at each step before any work. Web tools need explicit `args`.
- Without `max_task_calls`, the limit of a task follows its number of batches. With `pipeline`, a batch whose files name a module of the current one waits for it.
- The reviewer is told when a changed definition is imported or exported under another name. The engine no longer follows it from module to module.
- The review by the other provider is mandatory for every autonomous delivery, over all its batches. The rescue review by the same provider is removed and `"independent": false` is refused.
- The engine is split into modules without import cycle.
- Agents no longer receive the variables of the host that look like secrets, by a word of their name such as `SECRET_KEY` or by an address with a password.
- The review and development prompts hold each fact once: no root rules that the CLI already loads, no empty item, no repeated criterion.
- The state of a checkout is asked from Git once per step: 35 Git commands on the simulated batch instead of 46, and less time than before on every simulated scenario.
- The cost report has one row per phase, agent, model and effort. It counts failed calls and separates zero, unknown and partial counters.
- Removed the migration of the `availability` table and of audit receipts without provenance. Development versions wrote them, no numbered version did. An older receipt is audited again.

### Fixed

- A capture reads the content of every file, and refuses another Git repository or a link that leads outside the worktree, also when Git writes this link as a text file on Windows. A repository named by the environment is ignored, and a saved proof covers the program that the worktree really starts.
- The checks of a worktree import its own files, even when the main checkout is installed in editable mode. When it cannot be ensured, the task stops and keeps the work.
- A task has one controller at a time: a second one is refused at once, even during a quota wait. A delivered commit replaced between two batches stops the task.
- An edit of a file marked `assume-unchanged` or `skip-worktree` enters the captured tree. Set later, or in the source checkout, the mark stops the task: it could hide an edit until delivery. A sparse checkout is refused for the same reason.
- The Python of an approved command is recognized in every form: options, `py -V:3.12`, the first line of a script given to `py`, and programs installed by pip, pipx or uv anywhere. An unknown form was taken for a command that imports nothing, so its imports were not checked.
- A module removed by the work is no longer read in the main checkout through an editable install, a namespace package, the finder of setuptools or another import hook.
- A stop while the quota is read after a call no longer loses the plan, the development or the review that was just paid.
- The reviewer gets the names of the ignored files that the tests could read, since they are not delivered.
- A reading of the previous Codex account never authorizes a call for the new one.
- A verdict is saved as soon as it arrives, and an integration interrupted while Git writes the files can be completed. Files edited meanwhile are kept.
- Outside Windows, no run starts while an agent of a killed controller still works.
- The files imported by a project rule are protected like the rule, and a file that Git ignores is never sent to an agent.
- The login, account and sandbox questions no longer receive the keys that can pay.
- A quota refusal belongs to its account: another account used from the same folder is not blocked by it.
- A review prompt cut in transit cannot give a verdict: the tree to copy is its last field.
- Invalid counters and malformed native events no longer lose a result or a record. A damaged state is refused and kept.
- A late result cannot overwrite the next attempt.
- The recovery of an interrupted integration cannot overwrite an edit saved while it runs.
- An interrupted correction or escalation is made again, instead of counting as a failed attempt.
- A Codex account without a name allows no call.
- An input outside Git that changes during the checks is not proven, and a check that changes its result after the review stops the delivery.
- The review reads the diff of the validated tree, not of the live index.
- The usage database is private to the user from its first write, also when a quota reading creates it.
- Reject implementation requests without acceptance commands before launching an agent, and reject accepted verdicts unless implementation and checks both passed.
- Recognize structured Claude error results even when its exit code is zero.

- Documentation described the call budget as per-chat in places; it is enforced per `task_id`, with `session_id` recorded per call for traceability.

## [0.4.5] - 2026-11-27

### Changed

- Moved the hard agent call and peer-agent budget from chat `session_id` to `task_id`, so starting a new task in the same chat gets its own budget.
- Added `max_task_calls` and `max_task_peers` configuration keys (alongside `max_session_calls` and `max_session_peers`).
- Updated `usage_report`, tool descriptions, server `instructions`, and documentation to reflect per-task budgets.

## [0.4.4] - 2026-11-27

### Added

- Added configurable `max_session_calls` and `max_session_peers` in `config.json` (defaulting to 4 and 3).
- Added optional `parser` setting for custom CLI agents to reuse structured output and token-usage parsing.

### Fixed

- Close SQLite connections cleanly via `contextlib.closing` to avoid `ResourceWarning`s.
- Escalate `SIGTERM` to `SIGKILL` for active child process groups on server shutdown, including grandchildren holding `stdout` open.
- Bound CLI `stdout`/`stderr` collection in memory with a 2 MiB ring buffer while preserving the truncation marker.
- Validate `tools/call` against `tools_for_host()` dynamically.

## [0.4.3] - 2026-11-12

### Fixed

- Detect structured Antigravity and Codex failures even when their CLI exits with status zero.
- Return tool validation and execution errors using MCP's `isError` result field.
- Run MCP tool calls concurrently so the server can receive cancellation notifications during long agent calls.
- Stop cancelled child process groups and suppress responses for cancelled requests.

## [0.4.2] - 2026-11-12

### Added

- Added an enforced per-chat budget of four agent CLI calls and three distinct peer agents, keyed by a stable `session_id`.
- Added a local Codex plugin package with bundled MCP configuration and an agent-routing skill.
- Added server-level routing instructions for cost-aware delegation.
- Added selectable MCP hosts through `AGENT_ORCHESTRATOR_HOST`.
- Excluded the active host from peer tools to prevent recursive delegation.
- Renamed the project and bridge to host-neutral names.
- Added a shared JSON configuration for built-in and custom CLIs, preferred models, and per-task model profiles.
- Added separate preferred models for research and implementation roles.
- Published the Codex plugin package with a reusable routing skill.
- Set the maximum consultation and implementation call duration to two hours.

## 0.1.0 (2026)

### Added

- Added a local MCP bridge for consultation and delegated implementation with Antigravity, Claude Code, and OpenCode.
- Added separate Git worktrees for implementation results and reviewable diffs.
