"""Every number in the README is recomputed from the result files."""
import json
import re
from pathlib import Path

import merge

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "results" / "v0.1"
README = (ROOT / "README.md").read_text()


def summary():
    return json.loads((RUN / "summary.json").read_text())


def umed(v):
    v = sorted(v)
    return v[len(v) // 2]


def has(text):
    assert text in README, f"README should contain {text!r}"


def test_summary_is_reproducible_from_session_files():
    assert merge.merge(merge.load_run(str(RUN))) == summary()


def test_summary_agrees_with_the_original_v01_summary():
    old = json.loads((RUN / "summary_original.json").read_text())
    new = summary()
    for env in ("open", "urban"):
        for m in ("chipset", "spp_l1", "smoothed", "iono_free"):
            assert new["by_environment"][env][m] == old["by_environment"][env][m]


def test_headline_table():
    e = summary()["by_environment"]
    for env, label in (("open", "open sky, Mountain View"), ("urban", "urban, San Francisco")):
        c, s = e[env]["chipset"], e[env]["spp_l1"]
        has(f"| {label} | {c['n']} / {s['n']} | {c['median']:.2f} m | {s['median']:.2f} m |")


def test_counts():
    s = summary()
    devices = {r["device"] for r in s["sessions"]}
    has(f"{s['n_sessions']} drives and {s['n_device_runs']} device-runs")
    assert devices == {"Pixel4", "Pixel4XL", "Pixel4XLModded", "Mi8"}
    urban = [r for r in s["sessions"] if r["env"] == "urban"]
    assert len(urban) == 6 and len({r["session"][:10] for r in urban}) == 1
    has("Six urban device-runs, all on one day")


def test_matched():
    m = summary()["matched"]
    has(f"{m['pairs']:,} matched\n  pairs in {m['runs']} runs")
    has(f"median RMS {m['chipset_median_rms']:.2f} m for the phone's fix and {m['spp_l1_median_rms']:.2f} m")
    has(f"(median 95th percentile {m['chipset_median_p95']:.2f} m and {m['spp_l1_median_p95']:.2f} m)")


def test_availability():
    f = summary()["fix_rate_l1"]
    has(f"{f['min'] * 100:.1f}% to {f['max'] * 100:.0f}%")


def test_burst():
    d = json.loads((RUN / "session_2020-08-06-US-MTV-2.json").read_text())["Pixel4"]
    tr = d["err_traces"]
    big = [(t - tr["t0"], (e * e + n * n) ** 0.5) for t, e, n in tr["chipset"] if (e * e + n * n) ** 0.5 > 10]
    peak = max((e * e + n * n) ** 0.5 for _, e, n in tr["chipset"])
    has(f"more than 10 m off in {len(big)} one-second samples between\n  minutes "
        f"{round(big[0][0] / 60)} and {round(big[-1][0] / 60)}, peaking at {round(peak)} m")
    has(f"raw\n  solution's RMS was {d['spp_l1']['horiz_rms']:.2f} m against {d['chipset']['horiz_rms']:.2f} m")


def test_galileo_subset():
    g = json.loads((RUN / "gps_only_subset.json").read_text())
    idx = {(r["session"], r["device"]): r["spp_l1"] for r in summary()["sessions"]}
    pairs = [(v["gps_only_rms"], idx[tuple(k.split("/"))]) for k, v in g.items()]
    better = sum(1 for a, b in pairs if b < a)
    worse_days = {k.split("/")[0] for k, v in g.items() if idx[tuple(k.split("/"))] >= v["gps_only_rms"]}
    sessions = {k.split("/")[0] for k in g}
    has(f"subset of {len(sessions)} drives ({len(pairs)} recordings)")
    has(f"median RMS went from {umed([a for a, _ in pairs]):.2f} m to {umed([b for _, b in pairs]):.2f} m")
    has(f"Galileo helped in {better} of {len(pairs)} recordings")
    assert worse_days == {"2020-06-05-US-MTV-1"}
    assert len(pairs) - better == 3


def test_no_unsupported_numbers_left():
    for stale in ("39 drives", "53,983", "99.7", "9 of 11", "5.35", "9.54", "20-30 m"):
        assert stale not in re.sub(r"\| A7 .*\n", "", README), stale
