"""Size of what each installed CLI sends before any work, with the options of this project. No AI is called.

A server of this computer answers the CLI with an error and measures its first request. The CLI gets an empty profile and a
false key: no account is read, nothing leaves the computer.
"""
import argparse
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import settings

PROMPT = "Reply OK."


class Recorder(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        self.server.seen.append(self.rfile.read(int(self.headers.get("content-length") or 0)))
        self.send_response(400)
        self.end_headers()
        self.wfile.write(b'{"type":"error","error":{"type":"invalid_request_error","message":"measured"}}')

    def do_GET(self):
        self.send_error(404)

    def log_message(self, *args):
        pass


def first_request(argv, **env):
    """The first model request of this command, whose arguments hold {url}."""
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Recorder) as server, \
            tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
        server.seen = []
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = "http://127.0.0.1:%d" % server.server_port
        kept = {key: value for key, value in os.environ.items() if not key.startswith(("ANTHROPIC", "CLAUDE", "OPENAI", "CODEX"))}
        try:
            subprocess.run([part.replace("{url}", url) for part in argv], cwd=home, stdin=subprocess.DEVNULL, capture_output=True,
                           timeout=60, env=dict(kept, **{key: value.replace("{url}", url).replace("{home}", home) for key, value in env.items()}))
        except subprocess.TimeoutExpired:
            pass  # The request can have come: only its absence is a failure.
        server.shutdown()
        requests = [json.loads(body) for body in server.seen if body[:1] == b"{"]
    if not requests:
        raise RuntimeError("No request received from " + argv[0])
    return next((request for request in requests if request.get("tools")), requests[0])  # The later ones retry with fewer functions.


def size(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")))


def claude(options):
    request = first_request([shutil.which("claude") or "claude", *options, "--", PROMPT],
                            CLAUDE_CONFIG_DIR="{home}", ANTHROPIC_API_KEY="sk-ant-false", ANTHROPIC_BASE_URL="{url}",
                            CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1", CLAUDE_CODE_MAX_RETRIES="0")
    return dict(characters=size(request), instructions=size(request.get("system")), tools={
        tool["name"]: size(tool) for tool in request.get("tools", ())})


def codex(options):
    provider = 'model_providers.local={name="local",base_url="{url}/v1",env_key="FALSE_KEY",wire_api="responses",request_max_retries=0,stream_max_retries=0}'
    request = first_request([shutil.which("codex") or "codex", *options, "-c", 'model_provider="local"', "-c", provider,
                             "--", PROMPT], CODEX_HOME="{home}", FALSE_KEY="false")
    return dict(characters=size(request), instructions=size(request.get("instructions")), tools={
        tool.get("name") or tool["type"]: size(tool) for tool in request.get("tools", ())})


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    own, other = ([part for part in settings.AGENTS[agent]["args"]["implement"] if part != "{personal_mcp_off}"] for agent in ("claude", "codex"))
    own += ["--model", "sonnet"]
    print(json.dumps(dict(claude_all_tools=claude([part for part in own if part != settings.CLAUDE_TOOLS]), claude=claude(own),
                          codex=codex(other)), indent=2))
