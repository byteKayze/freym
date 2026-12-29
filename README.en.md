# FREYM

Same average/P99 does not imply the same cadence. Offline native Rust verifier for PresentMon CSV comparisons, with explicit process/swapchain selection, exact SHA-256 evidence, consecutive slow-frame runs, JSON and a 1080×1920 Russian-language SVG. A synthetic counterexample is in `examples/` (not real game performance).

```
freym list a.csv presents
freym list b.csv presents
freym compare a.csv 1 b.csv 1 presents new-output
```

`presents` requires `MsBetweenPresents`; `frametime` requires legacy `FrameTime`. Never mixes them, neither is physical display FPS. The report compares selected same-name applications only; same settings and scene are the user's responsibility. See Russian README and methodology. Explicitly counts missing/NA/NaN/nonpositive rows; no removal of large spikes. SHA evidence is not proof of authenticity of a capture. Consecutive >50 ms bursts are disabled if missing data or timestamp order unverified. Chart is max per frame-index bin, not a time plot. Export creates a new directory only. Regular UTF-8 CSVs up to 128 MiB / 2 million rows. Local processing, no device access or network. `cargo build --locked --release`; `python3 tests/acceptance.py target/release/freym`. Windows use `.exe`. Linux and Windows CI recipes included, native Windows verification required before publishing an EXE as tested. MIT.
