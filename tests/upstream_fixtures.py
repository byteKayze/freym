"""Single source of truth for pinned public PresentMon CSVs and their license."""
import hashlib
from pathlib import Path

REV = "02aa0982242107ff8241bf05e814ffea397663be"
ORIGIN = "https://raw.githubusercontent.com/GameTechDev/PresentMon/"
LICENSE = "PRESENTMON-LICENSE.txt"
MAX_BYTES = 4 * 1024 * 1024
EXPECTED = {
    LICENSE: ("LICENSE.txt", "4c949341b1893c8c6ad82f7fb4eedf622cd1fd9c22a9af8f19b2dac19d1947b6"),
    "test_case_0_v1.csv": ("Tests/Gold/test_case_0_v1.csv", "c44407ee31bf829f241a8e64d5e8f5e5209d042b312c46f2da0bd26e330a979f"),
    "test_case_1_v1.csv": ("Tests/Gold/test_case_1_v1.csv", "847c8ce11556d6308278aab665fd706fa730afe4e6d6fdd7fd4edfbe0b625e8b"),
    "test_case_0_v2.csv": ("Tests/Gold/test_case_0_v2.csv", "46a596f04065f76364f37eaf9b5edc064132a71daa8e7650c29cf2ef537041af"),
    "test_case_1_v2.csv": ("Tests/Gold/test_case_1_v2.csv", "744bb42853b8821f6c97ef6a7b5bd588617bf2fb1ab47ef955dba90c9c7a28d8"),
}


def verify_bytes(name, data):
    if len(data) > MAX_BYTES or hashlib.sha256(data).hexdigest() != EXPECTED[name][1]:
        raise ValueError(f"official PresentMon fixture/license SHA-256 mismatch: {name}")


def verify_file(root: Path, name: str):
    with (root / name).open("rb") as stream:
        verify_bytes(name, stream.read(MAX_BYTES + 1))
