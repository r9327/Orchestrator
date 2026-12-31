# Architecture

The autonomous CLI and the stdio MCP bridge use the same local Python engine and
SQLite ledger. Project permissions, branch, candidate paths and validation commands
come from a trusted host policy. Native providers keep their authentication and
configured model. The autonomous controller selects Codex and Claude. The original
MCP bridge also supports configured providers.

| Owner | Shared responsibility |
|---|---|
| settings | Provider configuration, native arguments, limits and the trusted policy |
| process | Bounded stdout/stderr, cancellation and process cleanup, used for providers, Git and tests. On Windows, windows_job ties each command to a job object that dies with the engine |
| store | Atomic budget, task state, call journal and resume in one private SQLite database |
| cli_events | One decode of the native events: answer, usage, session, limits |
| workspace | One writer per Git repository, worktree/base/scope checks, saved proof, exact-tree integration. `observe` is the only reading of the changes and marks of a checkout on which a decision rests. The resume of an interrupted delivery also compares HEAD alone |
| engine | One provider call, then one development with its local checks: open the lot, call the developer, judge the call, run the checks |
| pipeline | Optional: write the next independent lot during the review of the current one |
| validation.context / freeze / run | Applicable rules, policy checks and deterministic project commands |
| search | Lines that use a changed definition, neighbours of a change, and the files that a request is about. Text searches that resolve no module: a renamed definition is told, not followed. Reading hints, never a proof. They cover every tracked file, except the ones that could hold a secret: `paths` limits what a task can write, not what its reviewer must see |
| tools | Optional local programs, today ast-grep and Gitleaks: run outside the repository, no answer on any failure |
| library_docs | Public documentation that the policy asks for: the only network access that is not a provider, GitHub or its quota pages |
| capabilities.inventory / review_checks | Names and flags only, targeted ECC review data |
| skills | Optional: the choice of at most two verified advice cards for the developer or the reviewer of a lot. Local rules, no call |
| metrics | Own time of each local operation, CPU and memory of the engine and its commands, activity seen in Claude events. Names and numbers only, one row per run in the same database |
| quota_sources / quota_state | Reading of the subscription windows, and the only record of windows, accounts and provider refusals |
| routing | Subscription preflight, observed availability, one choice of the writer and the reviewer |
| controller | Plan when needed, worker, checks, seven-area audit, corrections and authorized publication |
| cli / Orchestrator.ps1 | Host configuration, prompt, resume, status and installation relay |
| agent_orchestrator | The stdio MCP server: tools, reports and protocol errors |

The internal dependency graph is acyclic. Keep settings, metrics,
process and other foundational modules independent of the controller; store / cli_events /
workspace / quota helpers feed routing and validation, then engine, pipeline, controller,
and the CLI/MCP entry points. Do not treat this grouping as a complete import list. A decision has one owner:
`validation.audit_passed` for an approval, `routing.choose` for the roles,
`store.reserve_agent_calls` for the budget, `workspace.require_proof` for a saved validation.

A state has one owner too. `store` alone reads and writes the task state and the call budget, `quota_state` the
quota windows, the accounts and the refusals of the providers. The MCP server reads and judges the call journal
inside the transactions of `store`. The phase of a task moves with the work: `engine` during a development, its checks
and its integration, `controller` when a review fails or a proof expires, `pipeline` for the lot written ahead.

For each lot the controller fixes scope, criteria and checks before the worker.
A non-complex lot on at most three known files with explicit criteria can combine planning and implementation when the policy permits it. The paths are exact or located by Git; multiple lots need explicit batch paths. A lot that publishes the final delivery requires a separate plan, as do the other cases that fail `controller.short_plan`. The reviewer must inspect the exact validated tree. A checkout whose edits Git was told to ignore is refused, and so is a Python that would import another checkout: the known limits are in [configuration](configuration.md#edits-hidden-from-git). The same
budget covers retries and review. A failed or unsupported audit cannot authorize
integration. A provider that wrote any part of the delivery, in this batch or an earlier
one, can never approve it, and no option lifts this rule. When the other provider is
unavailable the validated work waits.

With `pipeline`, the developer of the first lot writes the second one, unless its files name a module of the first, in its own
worktree and its own state while the other provider reviews the first. When both lots are
delivered, the number of calls is the same; when the first one stays blocked, the call that wrote the second is lost. Once the first lot is approved and committed, the second is merged on that
commit by Git, then checked and reviewed as part of the whole tree. A conflict, a path
outside the lot or a worktree changed meanwhile stops the merge and keeps the work.

A task has one controller at a time: it holds a small file beside the usage database until it ends, and a
second one is refused at once. The next lot starts only on the commit that was approved.
Outside Windows, an agent that outlives a killed controller still holds the repository lock:
a resume is refused until it ends or is stopped.
On Windows it ends with its controller.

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
state, behind locks where two calls can run together.

A worktree separates ordinary edits and is not an OS sandbox. The configured
executables, Git hooks and validation commands must be trusted. The engine starts no
model API, background learner or remote service. Provider counters remain
unavailable when the native CLI does not report them.
