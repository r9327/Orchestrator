# Contributing

Thanks for looking at Agent Orchestrator.

## Before you open a pull request

- **Open an issue first** for anything larger than a fix. A design that is
  discussed in an issue costs less than a design that is discovered to be
  wrong after it is built.
- **One concern per pull request.** A fix and a refactor are two pull
  requests.
- **Match the existing code.** Read a file in full before changing it, and
  follow the conventions you find there rather than the ones you would
  choose.

## House rules for the pull request

- `README.md` and the guides of `docs/` still describe the current behavior. If your
  change alters it, they change in the same pull request. They are in French, code and messages in English.
- `CHANGELOG.md` has an entry, if the change is visible to a user.
- New behaviour comes with a test.
- A card of `src/skill_cards/` is an original text. A change updates its digest in `src/skills.py`, its cases in
  `tests/skill_cases.json` and its line in [the plan of #22](docs/archive/roadmap/22-intelligent-skills.md).
- No new dependency without a reason written down next to it.

## Running the checks

```powershell
pip install -r requirements-dev.txt
python scripts/check.py
```

It runs every control of CI: lint, types, tests, launcher. The launcher test needs PowerShell 7 on Windows, the only
certified target. `python scripts/parallel_tests.py test_routing` runs only the modules that you name.
Ruff and Pyright are development tools only: the engine needs the standard library alone.

The [scripts](scripts/README.md) that measure the engine call no AI, except `lancer`, `defaut`, `comparer`
and `stabiliser` of `essai_reel.py`: these need an explicit agreement.

## Graphify, optional

A local graph of the code can guide the reading of this repository. The engine, CI and providers do not use it.
Checked version: `graphifyy==0.9.72`.

```powershell
uv tool install graphifyy==0.9.72 --python 3.13
graphify extract . --code-only --max-workers 4
graphify query "controller" --budget 800
graphify affected "run_batch()" --depth 2
```

The extraction calls no model. Its results stay in `graphify-out/`, outside Git. Do not use its skills, MCP server,
hooks, cloud or semantic options. The graph guides the reading, it replaces neither the sources nor the tests.
A file that it reports as partially read must be read directly.

## Commit messages

```
<area>: <what changed, in the imperative>

<why it changed, and what it rules out>
```

The subject says what the change does. The body says why, and it is the part
that matters: a commit message is the only place the reasoning survives
after everyone has forgotten it.

## Code of conduct

By participating you agree to abide by the
[Code of Conduct](CODE_OF_CONDUCT.md).
