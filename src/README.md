# Source

Python standard library only. `cli.py` is the command line, and the only entry point.

Path of a request: `cli` reads the policy, `controller` runs the lots, `routing` gives the roles, `engine` calls the developer in a worktree and runs the checks, `controller` asks the other provider for the review, then `workspace` integrates the approved tree. The [architecture](../docs/architecture.md) names the owner of each rule and the import order.
