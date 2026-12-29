#!/usr/bin/env python3
"""Metric semantics regressions: original candidate must fail, corrected build must pass."""
import csv
import json
import pathlib
import subprocess
import sys
import tempfile

BIN = pathlib.Path(sys.argv[1]).resolve()
failures = []
count = 0


def check(condition, name):
    global count
    count += 1
    print(("PASS " if condition else "FAIL ") + name, flush=True)
    if not condition:
        failures.append(name)


def capture(path, metric, timestamp, times, dropped=False):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        header = ["Application", "ProcessID", "SwapChainAddress", metric, timestamp]
        writer.writerow(header + (["Dropped"] if dropped else []))
        for t in times:
            writer.writerow(["Synthetic.exe", 1, "0x1", 60, t] + ([1] if dropped else []))


def compare(directory, case, metric, timestamp, times, dropped=False):
    a = directory / (case + "-a.csv")
    b = directory / (case + "-b.csv")
    capture(a, metric, timestamp, times, dropped)
    capture(b, metric, timestamp, times, dropped)
    out = directory / case
    p = subprocess.run(
        [str(BIN), "compare", str(a), "1", str(b), "1",
         "frametime" if metric == "FrameTime" else "presents", str(out)],
        capture_output=True, encoding="utf-8", timeout=10,
    )
    assert p.returncode == 0, (case, p.returncode, p.stderr)
    report = json.loads(p.stdout)
    assert report == json.loads((out / "report.json").read_text(encoding="utf-8"))
    return report, (out / "card.svg").read_text(encoding="utf-8")


with tempfile.TemporaryDirectory() as d:
    p = pathlib.Path(d)
    r, _ = compare(p, "v2-metric", "FrameTime", "CPUStartTime", [0, 60])
    check("PresentMon 2.x" in r["interpretation"] and
          "CPU" in r["interpretation"] and "not display FPS" in r["interpretation"],
          "FrameTime identifies v2 CPU frame-start interval")

    r, _ = compare(p, "official-qpc-ms", "FrameTime", "CPUStartQPCTime", [0.125, 60.125])
    s = r["baseline"]["stats"]
    check(s["chronological_check"] and s["longest_slow_run_ms"] == 120,
          "official --qpc_time_ms column enables row ordering")
    check(r["baseline"].get("timestamp_column") == "CPUStartQPCTime",
          "report records actual timestamp column")

    r, _ = compare(p, "qpc-reversal", "FrameTime", "CPUStartQPC",
                   [9007199254740993, 9007199254740992])
    s = r["baseline"]["stats"]
    check(not s["chronological_check"] and s["longest_slow_run_ms"] is None,
          "QPC one-tick reversal above binary64 precision disables series")

    r, _ = compare(p, "v1-qpc-reversal", "MsBetweenPresents", "QPCTime",
                   [9007199254740993, 9007199254740992])
    s = r["baseline"]["stats"]
    check(not s["chronological_check"] and s["longest_slow_run_ms"] is None,
          "v1 QPC one-tick reversal also disables series")

    r, svg = compare(p, "gapped-rows", "MsBetweenPresents", "TimeInMs",
                     [0, 500000], dropped=True)
    s = r["baseline"]["stats"]
    check(s["longest_slow_run_ms"] == 120 and
          "selected CSV rows" in r.get("row_run_interpretation", "") and
          "not verified elapsed time" in r.get("row_run_interpretation", ""),
          "row-only sum on a gapped trace explicitly not elapsed duration")
    check("не непрерывное время" in svg,
          "share-card carries row-run caveat without requiring JSON")
    check(any("dropped-marked" in warning for warning in r["warnings"]),
          "dropped-marked rows retained and explicitly warned")

print(f"PASS {count-len(failures)}/{count}; FAIL {len(failures)}")
if failures:
    sys.exit(1)
