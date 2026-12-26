"""Explicit, isolated installation plan for the pinned TUCH-Vision core."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import venv

PIN = "git+https://github.com/wcalmels/tuch-vision.git@441988db084e640a29461a59ee859d57946e1733"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--venv", required=True)
    p.add_argument("--apply", action="store_true", help="authorize environment creation and network package installation")
    a = p.parse_args()
    target = Path(a.venv).resolve()
    interpreter = target / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    cmd = [str(interpreter), "-m", "pip", "install", PIN]
    if target.exists():
        p.error("refusing to modify an existing environment; choose a new directory")
    result = {"environment": str(target), "install": cmd, "applied": False,
              "ocr": "Install the Tesseract executable and desired language separately; no automatic OS changes."}
    if a.apply:
        if sys.version_info < (3, 11):
            p.error("Python 3.11+ required")
        # No existing target is modified. A failed install leaves a new environment for inspection.
        venv.EnvBuilder(with_pip=True).create(target)
        subprocess.run(cmd, check=True, timeout=600)
        subprocess.run([str(interpreter), str(Path(__file__).with_name("audit.py")), "doctor"],
                       check=True, timeout=30)
        result["applied"] = True
    print(json.dumps(result))


if __name__ == "__main__":
    main()
