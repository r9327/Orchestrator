# Source

Python standard library only. `agent_orchestrator.py` is the MCP server: a host starts it directly, without installing a package. `cli.py` is the autonomous command line. Both use the same engine.

Path of a request: `cli` reads the policy, `controller` runs the lots, `routing` gives the roles, `engine` calls the developer in a worktree and runs the checks, `controller` asks the other provider for the review, then `workspace` integrates the approved tree. The [architecture](../docs/architecture.md) names the owner of each rule and the import order.
