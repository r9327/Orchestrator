# Architecture

The autonomous CLI and the stdio MCP bridge use the same local Python engine and
SQLite ledger. Project permissions, branch, candidate paths and validation commands
come from a trusted host policy. Native providers keep their authentication and
configured model. The autonomous controller selects Codex and Claude. The original
MCP bridge also supports configured providers.

| Owner | Shared responsibility |
|---|---|
| agent_orchestrator.load_config / cli_command / execute | Provider configuration, native command, one JSON decode, reported usage, session receipt |
| agent_orchestrator.run_local | Bounded stdout/stderr, cancellation and process cleanup, used for providers, Git and tests. On Windows, windows_job ties each command to a job object that dies with the engine |
| agent_orchestrator.reserve_agent_calls / progress | Atomic budget, task state and resume in the existing SQLite database |
| agent_orchestrator.developer_lock / snapshot / finish_task | One writer per Git repository, worktree/base/scope checks, exact-tree integration |
| validation.context / freeze / run | Applicable rules, local location of a request, policy checks and deterministic project commands |
| capabilities.inventory / review_checks | Names and flags only, targeted ECC review data |
| metrics | Own time of each local operation, CPU and memory of the engine and its commands, activity seen in Claude events. Names and numbers only, one row per run in the same database |
| routing | Subscription preflight, observed availability, role selection between batches |
| controller | Plan when needed, worker, checks, seven-area audit, corrections and authorized publication |
| cli / Orchestrator.ps1 | Host configuration, prompt, resume, status and installation relay |

For each lot the controller fixes scope, criteria and checks before the worker.
A task on at most three known files with explicit criteria, a pair of available
providers, a single batch and no publication can combine planning and
implementation. The files are named exactly or located by Git from the request. Other tasks keep
a separate plan. The reviewer must inspect the exact validated tree. The same
budget covers retries and review. A failed or unsupported audit cannot authorize
integration. Required independence blocks rescue self-review. An inline lot also requires
an independent reviewer if the pair becomes unavailable after development.

The MCP tools call the same execution, budget and worktree functions. They return
results to their host, which owns the review. The autonomous controller enforces
the review itself. The MCP outcome ledger and autonomous proof receipts serve
different contracts. Neither can replace the other.

A resumed native session omits unchanged rules and plan only after a real session
ID was observed and the context fingerprint matches. A new provider or lost session
receives the context again. Rules are reread on each attempt, so no persistent
context cache needs invalidation. Within one preparation, ancestor directories and
resolved rule files are visited once.

The process registry, cancellation events and engine configuration remain module
state. Runtime imports between the bridge and routing/validation remain a coupling.
The main file still owns multiple responsibilities. Splitting it alone would not
remove that coupling. No complete architectural separation is claimed for #14.

A worktree separates ordinary edits and is not an OS sandbox. The configured
executables, hooks and validation commands must be trusted. The engine starts no
model API, background learner or remote service. Provider counters remain
unavailable when the native CLI does not report them.
