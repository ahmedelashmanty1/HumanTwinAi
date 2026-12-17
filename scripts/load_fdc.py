#!/usr/bin/env python3
"""Download and load USDA FoodData Central (Foundation Foods + SR Legacy). Thin wrapper over the API's loader.

    python3 scripts/load_fdc.py download        # zips into FDC_DATA_DIR; records release dates and SHA-256 checksums
    python3 scripts/load_fdc.py load            # verify checksums, load the full releases into the database
    python3 scripts/load_fdc.py load --subset   # load the small committed subset (data/fdc/subset) used by CI
    python3 scripts/load_fdc.py subset          # rebuild the subset from the zips

Needs the variables from .env (DATABASE_URL, FDC_DATA_DIR). Raw files are never committed.
"""

import subprocess
import sys
from pathlib import Path

API = Path(__file__).resolve().parents[1] / "services" / "api"

if __name__ == "__main__":
    cmd = ["uv", "run", "--quiet", "python", "-m", "app.nutrition.fdc_load", *sys.argv[1:]]
    sys.exit(subprocess.run(cmd, cwd=API, check=False).returncode)
