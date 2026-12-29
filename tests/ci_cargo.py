"""Invoke the native pinned Cargo toolchain with path-safe, per-argument flags."""
import os
from pathlib import Path
import subprocess
import sys

VERSION = "1.85.1"


def private_roots(sysroot):
    home = Path.home()
    return [
        (Path.cwd(), "/freym"),
        (Path(os.environ.get("GITHUB_WORKSPACE", Path.cwd())), "/freym"),
        (Path(os.environ.get("CARGO_HOME", home / ".cargo")), "/cargo"),
        (Path(os.environ.get("RUSTUP_HOME", home / ".rustup")), "/rustup"),
        (Path(sysroot), "/rust"),
        (home, "/home/build"),
    ]


def path_variants(path):
    variants = set()
    for p in (path.absolute(), path.resolve()):
        for value in (str(p), p.as_posix()):
            variants.add(value)
            if os.name == "nt":
                variants.add(value.replace("/", "\\"))
                variants.add(value.replace("\\", "/"))
    return variants


def remap_flags(roots, is_windows):
    pairs = {}
    for path, replacement in roots:
        for value in path_variants(path):
            if value and not any(token in value for token in ("\0", "\n", "\r", "=", "\x1f")):
                pairs.setdefault(value, replacement)
    # Emit longer/specific prefixes last: rustc uses the last matching remap.
    flags = [
        f"--remap-path-prefix={value}={pairs[value]}"
        for value in sorted(pairs, key=lambda x: (len(x), x))
    ]
    flags.extend(["-C", "debuginfo=0", "-C", "strip=debuginfo"])
    if is_windows:
        flags.extend(["-C", "target-feature=+crt-static"])
    return flags


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in {"fmt", "clippy", "test", "build"}:
        raise SystemExit("usage: ci_cargo.py fmt|clippy|test|build [cargo arguments]")
    sysroot = subprocess.check_output(
        ["rustup", "run", VERSION, "rustc", "--print", "sysroot"], text=True
    ).strip()
    env = os.environ.copy()
    env.pop("RUSTFLAGS", None)
    env["CARGO_ENCODED_RUSTFLAGS"] = "\x1f".join(
        remap_flags(private_roots(sysroot), os.name == "nt")
    )
    env["CARGO_TARGET_DIR"] = str(Path.cwd() / "target")
    subprocess.run(
        ["cargo", "+" + VERSION, *sys.argv[1:]], env=env, check=True
    )


if __name__ == "__main__":
    main()
