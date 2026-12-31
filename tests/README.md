# Tests

The tests use temporary Git repositories, a real SQLite database and simulated providers. They do not contact provider services or require agent logins.

`python scripts/parallel_tests.py` runs them all on every core. `python scripts/parallel_tests.py test_routing test_quota_state` runs only these modules.

| File | Subject |
|---|---|
| test_controller, test_cli, test_projects | Whole runs, from the prompt to the commit |
| test_faults | A crash after each write of the state, a bad reviewer, a cut prompt |
| test_pipeline | A lot written during the review of the previous one |
| test_guarantees | Each refusal that protects an approval, and each wrong setting |
| test_parallel_tests | The parallel run succeeds only when each requested test ran and passed |
| test_publication | The pull request, the only push and the wait for CI |
| test_boundaries, test_stops | Untrusted values, damaged state, named stops |
| test_quota_*, test_routing, test_signals17 | Subscription windows and roles |
| test_outcomes | What the checks prove, and a secret found before the review |
| test_tools, test_library_docs | Optional tools, the search of the uses, public documentation |
| test_context14, test_sobriety, test_audit_cost | What each agent receives |
| test_engine | One agent call: command, answer, budget, process, checks |
