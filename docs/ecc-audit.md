> Historical design at b214b66. See the [replacement audit](selective-audit.md).

# ECC responsibility review against daeda77

Compared with [affaan-m/ECC](https://github.com/affaan-m/ECC/tree/88e768f5966094ce7ee163d205ce61c0a566ae31), MIT, copyright 2026 Affaan Mustafa. The package and both plugin manifests say 2.2.3. Release v2.2.3 resolves to c05b2d6, not the reviewed revision. The archive retains LICENSE. Recheck all executable content before changing the pin.

| Host responsibility | ECC counterpart | Decision before implementation |
|---|---|---|
| Orchestrator.ps1 install | scripts/lib/install-manifests.js, manifests/install-components.json and install-modules.json | Isolate the archive. Selecting tdd-workflow alone can install workflow-quality including dev-team and continuous-learning. Avoid global sync, npm dependencies and profile edits. |
| capabilities.inventory / manifest | .claude-plugin and .codex-plugin manifests, scripts/lib/context-selection.js | Keep provider permission checks separate from text retrieval. Installed metadata cannot establish availability in a noninteractive session. |
| controller.plan and implement_locked | scripts/lib/context-retrieval.js, search-first, iterative-retrieval, language skills, tdd-workflow | Reuse the pure upstream ranker over approved material. No new index on disk or agent launches. Keep scope and mandatory rules intact. |
| validation.context / preflight | strategic-compact, verification-loop | Use guidance only. Preserve local tests, Graphify cache keys and scoped rule walk. Remove redundant rule reads at launch where equivalent. |
| controller.review / audit_key | agents, commands/code-review.md | Enrich the single seven-area review. No slash command, model directive or independent verdict from Markdown. |
| routing.choose / progress / reserve_agent_calls | orch-* commands, learning, session hooks | Exclude. No equivalent exclusive Git lock, proof of CLI subscription, durable quota ledger or exact-tree recovery in those prompts. |
| run_local / store_usage | hooks, scripts/lib/llm-summary.js, .mcp.json | Do not activate. Summary can invoke Claude, DevTools MCP uses npx and observation can persist data. Codex hook trust remains user-controlled. Only the explicit installer contacts codeload.github.com for ECC. |
| developer_lock / deliver | commit, PR and CI commands | Keep Python. No equivalent exact SHA, authorized remote, branch and required checks enforcement by a command template. |

No native invocation proof for AgentShield, provider plugins, hooks, agents, MCP or commands. No evidence that ECC memory, telemetry or compaction can safely replace SQLite or the existing resume protocol. No changes to Atlas Doctor.

## Implemented boundary

The official ZIP holds 329 skill files, 72 agents and 99 legacy commands.
Only scripts/lib/context-retrieval.js runs, with a second SHA-256 on its
actual bytes, Node built-ins, restricted environment, five-second timeout
and data on stdin. The registry of reviewed lines in capabilities._EXCERPTS
limits advisory material to 16 resources. It supplies aliases to ECC retrieval.
The query uses up to 4096 characters of objective and 2048 of paths. These
limits never truncate the objective or rules given to a provider. Exact native
skill loading remains UNVERIFIED. No claim of full language coverage.

The process caches one verified set of excerpts. SQLite keeps a selection
key and resource IDs for corrections and review. Permission and collision
checks run again per worktree and provider. Native activation is not cached.
The existing progress table carries the review guidance hash into audit_key.
Historical receipts retain their original format. No second persistent index,
quota mechanism, model call, plan or background service.

Codex plugin add targets marketplaces. A version string cannot distinguish the
release from this commit. Its plugin manifest also loads .mcp.json and
hooks/codex-hooks.json. The Claude bundle enables hooks and contains model
directives. Neither was silently installed. In particular suggest-compact.js
reads transcripts and writes counters, and the session bootstrap resolves other
local installations. ECC_HOOKS_ENABLED=false, ECC_SKIP_OBSERVE=1 and
ECC_SKIP_LLM_SUMMARY=1 are sent to children. Arbitrary pre-existing hooks
and custom aliases are outside this guarantee. No native consent bypass.

## Independent review and cost

The first review rejected the implementation. Fixes preserve approved profile
bindings on update, reject linked launchers, accept historical receipts, check
the executable digest, suppress generic matches on “agents” and “patterns”,
avoid reading Claude MCP settings for plugin-only checks and reuse ranking
between the pair and the reviewer. Independent recheck of code tree
`c5a43d9d236a633257319129633a68e761fd669b` found no remaining reproducible
blocker within the local adapter. Native certification is excluded.

Physical lines and Python AST decision nodes relative to daeda77. Count each
If, For, While, IfExp, ExceptHandler, BoolOp and comprehension once. This
proxy is not cyclomatic complexity. PowerShell has line counts only.

| File | Lines before / after | Decisions before / after |
|---|---:|---:|
| src/agent_orchestrator.py | 1744 / 1754 | 561 / 565 |
| src/capabilities.py | 100 / 226 | 34 / 78 |
| src/cli.py | 116 / 125 | 39 / 42 |
| src/controller.py | 327 / 337 | 115 / 119 |
| src/ecc_install.py | 0 / 112 | 0 / 28 |
| Orchestrator.ps1 | 49 / 81 | — |
| scripts/benchmark.py | 70 / 77 | 11 / 12 |
| scripts/test-launcher.ps1 | 70 / 84 | — |
| tests/test_controller.py | 230 / 269 | 16 / 19 |
| tests/test_ecc.py | 0 / 68 | 0 / 0 |
| tests/test_ecc_install.py | 0 / 99 | 0 / 5 |

The host grew. The main cost is verified installation and capability selection.
Removed the discarded rule read on normal launch, duplicate dry-run inventory,
repeated preparation of check summaries and forwarding of raw preflight logs.
No parity evidence supports deleting the lock, role router, native sessions or
audit. End-to-end simplification and token savings remain unproven.
