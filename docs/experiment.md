# Experiment: histogram-blind stutter patterns

**Synthetic counterexample, not a GPU benchmark and not a novel scientific discovery.** Both captures contain exactly 900×10 ms and 100×60 ms. In A the 60 ms durations are separated by nine 10 ms durations; B places all 100 together. The labels `Synthetic.exe` and the exported graphic mark the demonstration as synthetic.

| Metric | A | B |
|---|---:|---:|
| Samples | 1000 | 1000 |
| Sum of duration | 15 s | 15 s |
| 1000 / mean duration | 66.667 | 66.667 |
| P99 | 60 ms | 60 ms |
| Slowest 1% mean FPS | 16.667 | 16.667 |
| Count >50 ms | 100 | 100 |
| Longest >50 ms run of adjacent selected rows | 1 | 100 |
| Longest run duration | 60 ms | 6000 ms |

B has a 100× longer sum of neighboring slow-duration rows in this complete synthetic trace while all histogram-derived statistics are identical. In arbitrary captures the same statistic is not proof of uninterrupted elapsed time or of capture completeness. This demonstrates why chronology can be useful when reporting frame pacing. It does not show a 100× real-world performance gain or a perceptual effect. The threshold is chosen for the demonstration. The metric is a simple order-aware descriptive statistic; not a new inference algorithm. Equal metrics do not prove equal rendering workloads.

Reproduce: `freym compare examples/isolated.csv 1 examples/clustered.csv 1 presents new-output`. The exact source hashes and measurements are in `examples/comparison/report.json`. Acceptance separately derives the numbers with Python and checks a seeded random trace, malformed and mixed inputs, real official golden fixtures. Official fixtures are captured/test data of DWM/Presenter, not gaming benchmarks.

## Scale check

One historical cloud Linux run of the original archive commit 7ca8e2d9412163d9a6984a237b0b1deaa5707802 processed two 500,000-row synthetic traces (40,673,982 input bytes) in 1.406 s, peak child RSS 28,776 KiB. See `SCALE-QA.txt`. Repeat with `python3 tests/scale.py`. Not a speedup claim or laptop benchmark.
