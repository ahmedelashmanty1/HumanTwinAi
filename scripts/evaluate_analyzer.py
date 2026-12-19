#!/usr/bin/env python3
"""Evaluate the photo models on a labelled photo set (NFR12). Thin wrapper over app.analyzer.evaluate.

    python3 scripts/evaluate_analyzer.py --photos DIR --adapters ollama:qwen3.5:9b,ollama:qwen2.5vl:7b
    (cd services/api && uv run python -m app.analyzer.datasets build)   # fetch/convert the photo sets first

The photo folder holds the photos and ground_truth.csv (see services/api/app/analyzer/datasets.py). Photos are never
committed; the report goes to docs/evaluation/. Needs OLLAMA_URL (http://localhost:11434 when run on the Mac).
"""

import subprocess
import sys
from pathlib import Path

API = Path(__file__).resolve().parents[1] / "services" / "api"

if __name__ == "__main__":
    cmd = ["uv", "run", "--quiet", "python", "-m", "app.analyzer.evaluate", *sys.argv[1:]]
    sys.exit(subprocess.run(cmd, cwd=API, check=False).returncode)
