"""Read-only evidence for a native run. Never prints prompts, config, raw logs or session IDs."""
import argparse
import contextlib
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import agent_orchestrator as bridge
from src.controller import audit_passed


def evidence(task):
    path = Path(bridge.USAGE_DB).resolve()
    if not path.is_file():
        return {"status": "NOT_RUN"}
    with contextlib.closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='progress'").fetchone():
            return {"status": "NOT_RUN"}
        row = db.execute("SELECT state FROM progress WHERE task_id=?", (task,)).fetchone()
        if not row:
            return {"status": "NOT_RUN"}
        state = json.loads(row[0])
        calls = []
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='agent_calls'").fetchone():
            for record in db.execute("SELECT * FROM agent_calls WHERE task_id=? ORDER BY id", (task,)):
                fields = ("agent", "mode", "duration_seconds", "exit_code", "timed_out",
                          "acceptance_status", *bridge.USAGE_FIELDS)
                call = {k: record[k] for k in ("model", *fields) if k in record.keys()}
                call.update(json.loads(record["details_json"] or "{}") if "details_json" in record.keys() else {},
                            model=call.get("model"))
                calls.append(call)
        return dict(status="RECORDED", calls=calls, sha=state.get("sha"),
                    delivery=state.get("delivery", "NOT_RUN"), ci=state.get("ci", "NOT_RUN"),
                    audit=bool(state.get("workflow") and audit_passed(state)),
                    review=state.get("review", "NOT_RUN"),
                    checks=[{k: check.get(k) for k in ("name", "status", "seconds")}
                            for check in state.get("checks", [])])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task")
    result = evidence(parser.parse_args().task)
    print(json.dumps(result, indent=2))
    sys.exit(3 if result["status"] == "NOT_RUN" else 0)
