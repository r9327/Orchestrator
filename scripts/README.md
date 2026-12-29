# Local scripts

- codex_plugin_mcp.py starts the shared stdio MCP engine.
- test-launcher.ps1 exercises the install, prompt, resume and removal path
  with native processes and simulated provider responses.
- native_evidence.py reads receipts and reported counters without printing prompts
  or native session IDs.
- parallel_tests.py runs the tests on every core, all of them or only the named
  modules. It fails when a test found was not run.
- benchmark.py measures an isolated simulated controller lot with real Git and
  validation. --bounded supplies explicit criteria, --complex uses two files,
  --correction forces a failed check before recovery, --resume confirms that a
  second invocation adds no provider call. --preflight adds a deterministic check.
  --tools uses the installed local tools, which are off otherwise.
  This script does not invoke an AI service or measure provider tokens.
- stress_tools.py loads and breaks the optional local tools: many files, many secrets, parallel runs, programs that
  crash, hang or answer nonsense. It needs ast-grep and Gitleaks. No AI, no network.
- essai_reel.py compares Orchestrator with one AI alone, and with two without it, on disposable repositories.
  Only its lancer, defaut and comparer commands call real models, from a terminal, after confirmation.
