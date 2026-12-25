# Source

The bridge lives in `agent_orchestrator.py` so an MCP host can start it directly without installing a package. It uses only the Python standard library.

The controller coordinates the existing bridge. The routing module selects
subscribed providers at batch boundaries. Validation runs approved local
commands. The capabilities module reads only requested local catalog entries.
The Windows helper keeps child processes in a private job.
