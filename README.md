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

## License and origin

[MIT](LICENSE), © Alexander Blinov for the engine imported from [agent-orchestrator](UPSTREAM.md). Its MCP bridge
was removed: Orchestrator drives Claude Code and Codex itself.

## Development

The engine uses only the Python standard library. Run the checks of the Windows CI, the only certified platform, with:

```powershell
python scripts/parallel_tests.py
python -m compileall -q src scripts
.\scripts\test-launcher.ps1
```

`python -m unittest discover -s tests -v` runs the same tests one after the other.
