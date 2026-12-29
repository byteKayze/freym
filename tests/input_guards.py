"""Non-regular input paths must fail without blocking on native Linux."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

binary = Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory() as td:
    root = Path(td)
    if os.name == "posix" and hasattr(os, "mkfifo"):
        fifo = root / "not-a-regular-file.csv"
        os.mkfifo(fifo)
        try:
            p = subprocess.run(
                [str(binary), "list", str(fifo), "presents"],
                capture_output=True, encoding="utf-8", timeout=2
            )
        except subprocess.TimeoutExpired:
            raise SystemExit("FAIL FIFO path blocked before regular-file validation")
        if p.returncode != 2 or "regular files only" not in p.stderr:
            raise SystemExit("FAIL FIFO path did not receive regular-file rejection")
        print("PASS named FIFO rejected without opening")
    p = subprocess.run(
        [str(binary), "list", str(root), "presents"],
        capture_output=True, encoding="utf-8", timeout=2
    )
    if p.returncode != 2:
        raise SystemExit("FAIL directory path accepted")
    print("PASS directory rejected")
