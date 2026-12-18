#!/usr/bin/env python3
"""Evaluate the photo models on a labelled photo set (NFR12). Thin wrapper over app.analyzer.evaluate.

    python3 scripts/evaluate_analyzer.py --photos DIR --adapters groq,ollama
    python3 scripts/evaluate_analyzer.py fetch-nutrition5k --out DIR --count 25

The photo folder holds the photos and ground_truth.csv (see services/api/app/analyzer/evaluate.py). Photos are never
committed; the report goes to docs/evaluation/. Needs the variables from .env (GROQ_API_KEY, OLLAMA_URL).
"""

import subprocess
import sys
from pathlib import Path

API = Path(__file__).resolve().parents[1] / "services" / "api"

if __name__ == "__main__":
    cmd = ["uv", "run", "--quiet", "python", "-m", "app.analyzer.evaluate", *sys.argv[1:]]
    sys.exit(subprocess.run(cmd, cwd=API, check=False).returncode)
