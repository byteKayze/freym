# Prior work and rationale (2026-12-29)

- [PresentMon console reference](https://github.com/GameTechDev/PresentMon/blob/main/README-ConsoleApplication.md): timing columns and why the metric must be explicit.
- [PresentMon #219](https://github.com/GameTechDev/PresentMon/issues/219): different interpretations of percentile FPS versus percentile frame time.
- [PresentMon #559](https://github.com/GameTechDev/PresentMon/issues/559): reported anomalous spikes and their effect on statistics. FREYM preserves spikes; it cannot tell measurement artifacts from real stalls.
- [CapFrameX](https://github.com/CXWorld/CapFrameX): established full capture/analysis suite, including stutters. FREYM does not claim novelty or replace it. Scope: anonymous vector share card + cross-platform native offline validation with explicit source hash and order-aware counterexample.
- [PresentMon golden fixtures](https://github.com/GameTechDev/PresentMon/tree/02aa0982242107ff8241bf05e814ffea397663be/Tests/Gold): pinned public upstream test data, fetched on demand; compare v1 and v2 separately. No inference about market share, demand or star count beyond cited problem reports.
