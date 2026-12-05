"""Run the source checkout without installing the Python package."""

import runpy
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
    runpy.run_module("repository_analysis.cli", run_name="__main__")
