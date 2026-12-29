use serde::Serialize;
use sha2::{Digest, Sha256};
use std::{
    collections::{BTreeMap, BTreeSet},
    env,
    fs::{self, File},
    io::{self, Read, Write},
    path::Path,
};
const MAX_BYTES: u64 = 128 * 1024 * 1024;
const MAX_ROWS: usize = 2_000_000;
type R<T> = Result<T, String>;
#[derive(Clone, Debug, Serialize, Ord, PartialOrd, Eq, PartialEq)]
struct Key {
    application: String,
    pid: u32,
    swapchain: String,
}
#[derive(Clone, Copy)]
enum Timestamp {
    Counter(u64),
    Numeric(f64),
}
#[derive(Default)]
struct Group {
    samples: Vec<f64>,
    missing: usize,
    nonpositive: usize,
    dropped: usize,
    has_dropped: bool,
    last_time: Option<Timestamp>,
    order_error: bool,
    time_column: bool,
}
struct Trace {
    sha256: String,
    metric: String,
    timestamp_column: Option<String>,
    groups: BTreeMap<Key, Group>,
}
#[derive(Debug, Serialize)]
struct Summary {
    rows: usize,
    valid: usize,
    missing: usize,
    nonpositive: usize,
    dropped: Option<usize>,
    duration_s: f64,
    avg_fps: f64,
    p50_ms: f64,
    p95_ms: f64,
    p99_ms: f64,
    max_ms: f64,
    slow1_mean_fps: f64,
    slow1_samples: usize,
    over_50ms: usize,
    over_1000ms: usize,
    longest_slow_run_frames: Option<usize>,
    longest_slow_run_ms: Option<f64>,
    slow_time_pct: f64,
    chronological_check: bool,
}
#[derive(Serialize)]
struct Slice<'a> {
    sha256: &'a str,
    group: &'a Key,
    timestamp_column: Option<&'a str>,
    stats: Summary,
}
#[derive(Serialize)]
struct Report<'a> {
    schema: u8,
    metric: &'a str,
    interpretation: &'a str,
    row_run_interpretation: &'static str,
    baseline: Slice<'a>,
    candidate: Slice<'a>,
    mean_change_pct: f64,
    warnings: Vec<String>,
}
fn read(path: &Path) -> R<Vec<u8>> {
    // Reject ordinary non-regular paths before an open can block (e.g. a FIFO).
    // Check the opened handle as well; this is not race protection against path replacement.
    if !fs::metadata(path)
        .map_err(|e| format!("{}: {e}", path.display()))?
        .is_file()
    {
        return Err("regular files only".into());
    }
    let f = File::open(path).map_err(|e| format!("{}: {e}", path.display()))?;
    if !f.metadata().map_err(|e| e.to_string())?.is_file() {
        return Err("regular files only".into());
    }
    let mut b = Vec::new();
    f.take(MAX_BYTES + 1)
        .read_to_end(&mut b)
        .map_err(|e| e.to_string())?;
    if b.len() as u64 > MAX_BYTES {
        return Err("CSV exceeds 128 MiB".into());
    }
    Ok(b)
}
fn parse(bytes: &[u8], metric: &str) -> R<Trace> {
    let canonical = match metric {
        "presents" => "MsBetweenPresents",
        "frametime" => "FrameTime",
        _ => return Err("metric must be presents or frametime".into()),
    };
    let mut rd = csv::ReaderBuilder::new()
        .flexible(false)
        .from_reader(bytes.strip_prefix(b"\xef\xbb\xbf").unwrap_or(bytes));
    let h = rd.headers().map_err(|e| e.to_string())?.clone();
    let mut seen = BTreeSet::new();
    for x in h.iter() {
        if !seen.insert(x.to_ascii_lowercase()) {
            return Err(format!("duplicate CSV header: {x}"));
        }
    }
    let col = |name: &str| {
        h.iter()
            .position(|x| x.eq_ignore_ascii_case(name))
            .ok_or_else(|| format!("missing column: {name}"))
    };
    let (app, pid, swap, m) = (
        col("Application")?,
        col("ProcessID")?,
        col("SwapChainAddress")?,
        col(canonical)?,
    );
    let dr = col("Dropped").ok();
    let tc = [
        "TimeInMs",
        "TimeInSeconds",
        "CPUStartTimeInMs",
        "CPUStartQPCTime",
        "CPUStartQPC",
        "CPUStartTime",
        "QPCTime",
    ]
    .into_iter()
    .find_map(|name| col(name).ok().map(|j| (j, name)));
    let mut groups: BTreeMap<Key, Group> = BTreeMap::new();
    for (i, row) in rd.records().enumerate() {
        if i >= MAX_ROWS {
            return Err("CSV exceeds 2 million rows".into());
        };
        let r = row.map_err(|e| e.to_string())?;
        let fail = |why: &str| format!("row {}: {why}", i + 2);
        let application = r[app].trim().to_string();
        if application.is_empty()
            || application.chars().count() > 256
            || application.chars().any(|c| c.is_control())
        {
            return Err(fail("invalid application name"));
        }
        let p = r[pid]
            .parse::<u32>()
            .map_err(|_| fail("invalid ProcessID"))?;
        let raw = r[swap].trim();
        let hex = raw
            .strip_prefix("0x")
            .or_else(|| raw.strip_prefix("0X"))
            .ok_or_else(|| fail("invalid SwapChainAddress"))?;
        let addr = u64::from_str_radix(hex, 16).map_err(|_| fail("invalid SwapChainAddress"))?;
        let g = groups
            .entry(Key {
                application,
                pid: p,
                swapchain: format!("0x{addr:X}"),
            })
            .or_default();
        if let Some((j, name)) = tc {
            g.time_column = true;
            // QPC counts are integers. Binary64 can collapse distinct ticks above 2^53.
            let value = if matches!(name, "CPUStartQPC" | "QPCTime") {
                r[j].trim().parse::<u64>().ok().map(Timestamp::Counter)
            } else {
                r[j].trim()
                    .parse::<f64>()
                    .ok()
                    .filter(|v| v.is_finite())
                    .map(Timestamp::Numeric)
            };
            if let Some(v) = value {
                if g.last_time.is_some_and(|p| match (p, v) {
                    (Timestamp::Counter(p), Timestamp::Counter(v)) => v < p,
                    (Timestamp::Numeric(p), Timestamp::Numeric(v)) => v < p,
                    _ => true,
                }) {
                    g.order_error = true;
                }
                g.last_time = Some(v);
            } else {
                g.order_error = true;
            }
        }
        if let Some(j) = dr {
            g.has_dropped = true;
            match r[j].trim() {
                "0" => {}
                "1" => g.dropped += 1,
                _ => return Err(fail("invalid Dropped value")),
            }
        }
        let v = r[m].trim();
        if v.is_empty() || v.eq_ignore_ascii_case("NA") || v.eq_ignore_ascii_case("nan") {
            g.missing += 1;
            continue;
        }
        let n = v
            .parse::<f64>()
            .map_err(|_| fail("invalid metric number"))?;
        if !n.is_finite() || n.abs() > 86_400_000.0 {
            return Err(fail("non-finite or implausible metric"));
        }
        if n <= 0.0 {
            g.nonpositive += 1;
            continue;
        }
        if n < 0.000001 {
            return Err(fail("metric smaller than one nanosecond"));
        }
        g.samples.push(n);
    }
    if groups.is_empty() {
        return Err("no data rows".into());
    }
    Ok(Trace {
        sha256: format!("{:x}", Sha256::digest(bytes)),
        metric: canonical.into(),
        timestamp_column: tc.map(|(j, _)| h[j].to_owned()),
        groups,
    })
}
fn stats(g: &Group) -> R<Summary> {
    let mut a = g.samples.clone();
    if a.is_empty() {
        return Err("selected group has no positive samples".into());
    }
    a.sort_by(f64::total_cmp);
    let n = a.len();
    let p = |pct: usize| a[(n * pct).div_ceil(100).saturating_sub(1)];
    let k = n.div_ceil(100);
    let sum: f64 = a.iter().sum();
    let slow: f64 = a[n - k..].iter().sum();
    let mut run = 0usize;
    let mut run_ms = 0.;
    let mut longest = 0usize;
    let mut longest_ms = 0.0_f64;
    for &v in &g.samples {
        if v > 50. {
            run += 1;
            run_ms += v;
            longest = longest.max(run);
            longest_ms = longest_ms.max(run_ms);
        } else {
            run = 0;
            run_ms = 0.;
        }
    }
    let chronological = g.time_column && !g.order_error;
    let eligible = chronological && g.missing + g.nonpositive == 0;
    Ok(Summary {
        rows: n + g.missing + g.nonpositive,
        valid: n,
        missing: g.missing,
        nonpositive: g.nonpositive,
        dropped: g.has_dropped.then_some(g.dropped),
        duration_s: sum / 1000.,
        avg_fps: n as f64 * 1000. / sum,
        p50_ms: p(50),
        p95_ms: p(95),
        p99_ms: p(99),
        max_ms: a[n - 1],
        slow1_mean_fps: k as f64 * 1000. / slow,
        slow1_samples: k,
        over_50ms: a.iter().filter(|x| **x > 50.).count(),
        over_1000ms: a.iter().filter(|x| **x > 1000.).count(),
        longest_slow_run_frames: eligible.then_some(longest),
        longest_slow_run_ms: eligible.then_some(longest_ms),
        slow_time_pct: 100. * a.iter().filter(|x| **x > 50.).sum::<f64>() / sum,
        chronological_check: chronological,
    })
}
fn select(t: &Trace, i: usize) -> R<(&Key, &Group)> {
    let ix = i.checked_sub(1).ok_or("group numbers start at 1")?;
    t.groups
        .iter()
        .nth(ix)
        .ok_or_else(|| format!("group {i} missing; run list"))
}
fn report<'a>(a: &'a Trace, ai: usize, b: &'a Trace, bi: usize) -> R<Report<'a>> {
    if a.metric != b.metric {
        return Err("mixed metrics refused".into());
    }
    let (ak, ag) = select(a, ai)?;
    let (bk, bg) = select(b, bi)?;
    if !ak.application.eq_ignore_ascii_case(&bk.application) {
        return Err("different applications: comparison refused".into());
    }
    let sa = stats(ag)?;
    let sb = stats(bg)?;
    let mut w = Vec::new();
    for (n, s) in [("A", &sa), ("B", &sb)] {
        if s.valid < 100 {
            w.push(format!(
                "{n}: fewer than 100 valid samples; 1% tail is 1 sample"
            ))
        }
        if s.missing + s.nonpositive > 0 {
            w.push(format!(
                "{n}: {} missing, {} nonpositive excluded",
                s.missing, s.nonpositive
            ))
        }
        if !s.chronological_check {
            w.push(format!(
                "{n}: chronological order unavailable; burst metric disabled"
            ));
        }
        if let Some(n_dropped) = s.dropped.filter(|&d| d > 0) {
            w.push(format!(
                "{n}: {n_dropped} dropped-marked rows retained; display coverage not verified"
            ));
        }
        if s.over_1000ms > 0 {
            w.push(format!(
                "{n}: {} samples > 1000 ms, retained",
                s.over_1000ms
            ))
        }
    }
    let ratio = sa.duration_s / sb.duration_s;
    if !(0.8..=1.25).contains(&ratio) {
        w.push("Sample-duration mismatch >25%; compare equivalent gameplay segments".into())
    }
    let delta = (sb.avg_fps / sa.avg_fps - 1.) * 100.;
    let interp = if a.metric == "MsBetweenPresents" {
        "Application Present() cadence; not display FPS"
    } else {
        "PresentMon 2.x FrameTime: CPU start to next CPU frame start; not display FPS or MsBetweenPresents"
    };
    Ok(Report {
        schema: 1,
        metric: &a.metric,
        interpretation: interp,
        row_run_interpretation: "Consecutive selected CSV rows with metric >50 ms; sum of metric values, not verified elapsed time. Missing/nonpositive values or invalid ordering disable the series; capture gaps and displayed-frame continuity are not verified.",
        baseline: Slice {
            sha256: &a.sha256,
            group: ak,
            timestamp_column: a.timestamp_column.as_deref(),
            stats: sa,
        },
        candidate: Slice {
            sha256: &b.sha256,
            group: bk,
            timestamp_column: b.timestamp_column.as_deref(),
            stats: sb,
        },
        mean_change_pct: delta,
        warnings: w,
    })
}
fn xml(s: &str) -> String {
    s.replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
        .replace('"', "&quot;")
        .replace('\'', "&apos;")
}
fn card(r: &Report, ag: &Group, bg: &Group) -> String {
    let a = &r.baseline.stats;
    let b = &r.candidate.stats;
    let mut s = String::from(
        r##"<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1920" viewBox="0 0 1080 1920"><defs><linearGradient id="bg" x2="1" y2="1"><stop stop-color="#101826"/><stop offset="1" stop-color="#15132b"/></linearGradient></defs><rect width="1080" height="1920" fill="url(#bg)"/><g font-family="DejaVu Sans, Arial, sans-serif" fill="#eef2ff"><rect x="72" y="110" rx="25" width="182" height="65" fill="#23384d"/><text x="98" y="154" font-size="26" font-weight="bold" fill="#7af3d9">ФРЕЙМ</text><text x="72" y="258" font-size="67" font-weight="bold">ДВА ПРОГОНА</text><text x="74" y="314" font-size="32" fill="#a3b6d2">Сравнение времени кадра • A / B</text>"##,
    );
    if r.baseline.group.application == "Synthetic.exe"
        && r.candidate.group.application == "Synthetic.exe"
    {
        s = s.replace(
            "Сравнение времени кадра • A / B",
            "СИНТЕТИЧЕСКИЙ ПРИМЕР • A / B",
        );
    }
    let compact = |x: f64, precision: usize| {
        if x.abs() >= 10_000.0 || (x != 0. && x.abs() < 0.01) {
            format!("{x:.1e}")
        } else {
            format!("{x:.precision$}")
        }
    };
    use std::fmt::Write as _;
    let _ = write!(
        s,
        r##"<text x="74" y="364" font-size="27" fill="#9cbed4">{}</text><rect x="72" y="402" width="936" height="460" rx="42" fill="#202b3b" stroke="#3e5069" stroke-width="2"/><text x="108" y="463" font-size="29" fill="#9cbed4">1000 / СРЕДНЕЕ МС • НЕ FPS ЭКРАНА</text><text x="108" y="525" font-size="30" fill="#bbabff">A • {:} выборок</text><text x="108" y="620" font-size="86" font-weight="bold">{}</text><text x="575" y="525" font-size="30" fill="#7af3d9">B • {:} выборок</text><text x="575" y="620" font-size="86" font-weight="bold">{}</text><rect x="108" y="675" width="864" height="3" fill="#49576d"/><text x="108" y="737" font-size="34">Изменение среднего</text><text x="108" y="813" font-size="62" font-weight="bold" fill="#e2d9ff">{}%</text>"##,
        xml(r.metric),
        a.valid,
        compact(a.avg_fps, 1),
        b.valid,
        compact(b.avg_fps, 1),
        if r.mean_change_pct >= 0. {
            format!("+{}", compact(r.mean_change_pct, 1))
        } else {
            compact(r.mean_change_pct, 1)
        }
    );
    let _ = write!(
        s,
        r##"<rect x="72" y="896" width="936" height="235" rx="35" fill="#171f32" stroke="#3e5069"/><text x="108" y="950" font-size="30" fill="#b2bdd8">P99 (мс) • меньше лучше</text><text x="108" y="1040" font-size="60" font-weight="bold" fill="#bbabff">{}</text><text x="575" y="1040" font-size="60" font-weight="bold" fill="#7af3d9">{}</text><text x="108" y="1098" font-size="27" fill="#b2bdd8">Ряд >50 мс: {}</text><text x="575" y="1098" font-size="27" fill="#b2bdd8">Ряд >50 мс: {}</text><rect x="72" y="1165" width="936" height="320" rx="35" fill="#171f32" stroke="#3e5069"/><text x="108" y="1218" font-size="26" fill="#b2bdd8">ПИКИ ПО ПОРЯДКУ КАДРОВ / ОДНА ШКАЛА</text>"##,
        compact(a.p99_ms, 2),
        compact(b.p99_ms, 2),
        a.longest_slow_run_ms
            .map(|x| format!("{} мс", compact(x, 0)))
            .unwrap_or("н/д".into()),
        b.longest_slow_run_ms
            .map(|x| format!("{} мс", compact(x, 0)))
            .unwrap_or("н/д".into())
    );
    let top = a.max_ms.max(b.max_ms);
    for (g, c, y) in [(ag, "#bbabff", 1324.), (bg, "#7af3d9", 1432.)] {
        let bins = g.samples.len().min(160);
        let _ = write!(s, "<path d=\"M108 {y} H972\" stroke=\"#44526b\"/>");
        for i in 0..bins {
            let lo = i * g.samples.len() / bins;
            let hi = (i + 1) * g.samples.len() / bins;
            let max = g.samples[lo..hi].iter().copied().fold(0., f64::max);
            let x = 108. + 864. * i as f64 / bins as f64;
            let h = 78. * max / top;
            let _ = write!(
                s,
                "<path d=\"M{x:.2} {y:.2} v-{h:.2}\" stroke=\"{c}\" stroke-width=\"3\"/>"
            );
        }
    }
    let flag = if r.warnings.is_empty() {
        "Одинаковый столбец; проверьте условия и полноту."
    } else {
        "Есть оговорки; см. report.json перед публикацией."
    };
    let _ = write!(
        s,
        r##"<text x="74" y="1548" font-size="28" fill="#a3b6d2">Шкала {} мс • {} / {} с выборок</text><text x="74" y="1587" font-size="23" fill="#a3b6d2">Сумма соседних строк, не непрерывное время.</text><text x="74" y="1624" font-size="29" fill="#ffda92">{}</text><text x="74" y="1686" font-size="27" fill="#a3b6d2">Исключено: A {} • B {} • пики не удаляются</text><text x="74" y="1760" font-size="24" fill="#8498b2">SHA A {} · B {}</text><text x="74" y="1820" font-size="26" fill="#a3b6d2">Локальная аналитика CSV • FREYM 0.1.0</text></g></svg>"##,
        compact(top, 1),
        compact(a.duration_s, 2),
        compact(b.duration_s, 2),
        flag,
        a.missing + a.nonpositive,
        b.missing + b.nonpositive,
        &r.baseline.sha256[..12],
        &r.candidate.sha256[..12]
    );
    s
}
fn usage() {
    eprintln!("ФРЕЙМ / FREYM 0.1.0 — сравнение PresentMon CSV\nfreym list <CSV> <presents|frametime>\nfreym compare <CSV A> <group A> <CSV B> <group B> <presents|frametime> <new output directory>\nOutputs: report.json, card.svg (1080×1920); no original changes.")
}
fn run(args: &[String]) -> R<()> {
    match args {
        [cmd] if cmd == "--help" || cmd == "-h" => {
            usage();
            Ok(())
        }
        [cmd, p, m] if cmd == "list" => {
            let t = parse(&read(Path::new(p))?, m)?;
            println!("{} · SHA-256 {}", t.metric, t.sha256);
            for (i, (k, g)) in t.groups.iter().enumerate() {
                println!(
                    "{:>3}  {:>7} valid | {:>5} excluded | {} (PID {}, {})",
                    i + 1,
                    g.samples.len(),
                    g.missing + g.nonpositive,
                    k.application,
                    k.pid,
                    k.swapchain
                )
            }
            Ok(())
        }
        [cmd, ap, ai, bp, bi, m, out] if cmd == "compare" => {
            let a = parse(&read(Path::new(ap))?, m)?;
            let b = parse(&read(Path::new(bp))?, m)?;
            let ai = ai.parse().map_err(|_| "invalid group A")?;
            let bi = bi.parse().map_err(|_| "invalid group B")?;
            let r = report(&a, ai, &b, bi)?;
            let svg = card(&r, select(&a, ai)?.1, select(&b, bi)?.1);
            let j = serde_json::to_string_pretty(&r).map_err(|e| e.to_string())?;
            let dir = Path::new(out);
            fs::create_dir(dir).map_err(|e| format!("new output folder required: {e}"))?;
            for (name, bytes) in [("report.json", j.as_bytes()), ("card.svg", svg.as_bytes())] {
                let mut f = fs::OpenOptions::new()
                    .create_new(true)
                    .write(true)
                    .open(dir.join(name))
                    .map_err(|e| e.to_string())?;
                f.write_all(bytes).map_err(|e| e.to_string())?;
                f.sync_all().map_err(|e| e.to_string())?
            }
            println!("{j}");
            Ok(())
        }
        _ => {
            usage();
            Err("invalid arguments".into())
        }
    }
}
fn main() {
    let args: Vec<String> = env::args().skip(1).collect();
    if let Err(e) = run(&args) {
        let _ = writeln!(io::stderr(), "FREYM: {e}");
        std::process::exit(2)
    }
}
