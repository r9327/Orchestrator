#!/usr/bin/env python3
"""Launch the bundled MCP bridge with Codex selected as the orchestrator."""
import os
import sys
from pathlib import Path

plugin_root = Path(__file__).resolve().parents[1]
os.environ["AGENT_ORCHESTRATOR_HOST"] = "codex"
sys.path.insert(0, str(plugin_root))
from src.agent_orchestrator import main

main()
