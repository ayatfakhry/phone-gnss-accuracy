"""Every v0.2 number in the README is recomputed from results/v0.2."""
import json
from pathlib import Path

import merge

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "results" / "v0.2"
README = (ROOT / "README.md").read_text()
FLAT = " ".join(README.split())


def summary():
    return json.loads((RUN / "summary.json").read_text())


def umed(v):
    v = sorted(v)
    return v[len(v) // 2]


def has(text):
    flat = " ".join(text.split())
    assert flat in FLAT, f"README should contain {text!r}"


def test_summary_is_reproducible_from_session_files():
    assert merge.merge(merge.load_run(str(RUN))) == summary()


def test_every_run_used_klobuchar():
    assert summary()["pipeline_versions"] == ["0.2.0"]
    assert all(r["klobuchar"] for r in summary()["sessions"])


def test_headline_table():
    e = summary()["by_environment"]
    for env, label in (("open", "open sky, Mountain View"), ("urban", "urban, San Francisco")):
        c, s = e[env]["chipset"], e[env]["spp_l1"]
        has(f"| {label} | {c['n']} / {s['n']} | {c['median']:.2f} m | {s['median']:.2f} m |")


def test_improvement_over_v01():
    e = summary()["by_environment"]
    old = json.loads((ROOT / "results" / "v0.1" / "summary.json").read_text())["by_environment"]
    has(f"from {old['open']['spp_l1']['median']:.2f} m to {e['open']['spp_l1']['median']:.2f} m open sky")
    has(f"from {old['urban']['spp_l1']['median']:.2f} m to {e['urban']['spp_l1']['median']:.2f} m urban")


def test_matched():
    m = summary()["matched"]
    has(f"{m['pairs']:,} matched pairs in {m['runs']} runs")
    has(f"median\n  RMS {m['chipset_median_rms']:.2f} m for the phone's fix and {m['spp_l1_median_rms']:.2f} m")
    has(f"(median\n  95th percentile {m['chipset_median_p95']:.2f} m and {m['spp_l1_median_p95']:.2f} m)")


def test_availability():
    f = summary()["fix_rate_l1"]
    has(f"{f['min'] * 100:.1f}% to {f['max'] * 100:.0f}%")


def test_p1_klobuchar():
    e = summary()["by_environment"]
    assert e["open"]["spp_l1"]["median"] < e["open"]["spp_l1_noiono"]["median"]
    has(f"open-sky median fell from {e['open']['spp_l1_noiono']['median']:.2f} m without the correction "
        f"to {e['open']['spp_l1']['median']:.2f} m with it")
    rows = [r for r in summary()["sessions"] if r["spp_l1"] and r["spp_l1_noiono"]]
    worse = [r for r in rows if r["spp_l1"] >= r["spp_l1_noiono"]]
    margins = [r["spp_l1"] - r["spp_l1_noiono"] for r in worse]
    has(f"{min(margins):.3f} m to {max(margins):.2f} m worse in {len(worse)} of the {len(rows)} runs")


def test_p2_smoothing():
    e = summary()["by_environment"]
    rows = [r for r in summary()["sessions"] if r["hatch_smoothed_fraction"] is not None]
    assert umed([r["hatch_smoothed_fraction"] for r in rows]) >= 0.5
    has(f"on the median run {umed([r['hatch_smoothed_fraction'] for r in rows]) * 100:.0f}% of L1 carrier "
        f"observations are smoothed rather than reset")
    has(f"open-sky smoothing gives {e['open']['smoothed']['median']:.2f} m against "
        f"{e['open']['spp_l1']['median']:.2f} m raw")
    label = {"Pixel4": "Pixel 4", "Pixel4XL": "Pixel 4 XL",
             "Pixel4XLModded": "Pixel 4 XL, modified antenna", "Mi8": "Xiaomi Mi 8"}
    low = [r for r in rows if r["hatch_smoothed_fraction"] < 0.5]
    for r in low:
        has(f"{r['hatch_smoothed_fraction'] * 100:.1f}% on {r['session']} ({label[r['device']]})")


def test_p3_p4_p5():
    m, rows = summary()["matched"], summary()["sessions"]
    assert m["chipset_median_rms"] < m["spp_l1_median_rms"]
    has(f"matched median {m['chipset_median_rms']:.2f} m against {m['spp_l1_median_rms']:.2f} m")
    l1 = [r["spp_l1"] for r in rows if r["spp_l1"]]
    gps = [r["spp_l1_gps"] for r in rows if r["spp_l1_gps"]]
    assert umed(l1) <= umed(gps)
    better = sum(1 for r in rows if r["spp_l1"] and r["spp_l1_gps"] and r["spp_l1"] < r["spp_l1_gps"])
    has(f"pooled median {umed(l1):.2f} m with GPS and Galileo against {umed(gps):.2f} m with GPS only, "
        f"better in all {better} runs")
    anomaly = [r for r in rows if r["session"] == "2020-06-05-US-MTV-1"]
    assert len(anomaly) == 3
    assert all(r["spp_l1"] <= r["spp_l1_gps"] for r in anomaly)


def test_iono_free_reported_as_is():
    e = summary()["by_environment"]
    has(f"{e['open']['iono_free']['median']:.2f} m open sky and\n  {e['urban']['iono_free']['median']:.2f} m urban")


def test_missing_chipset_is_stated():
    rows = summary()["sessions"]
    missing = [r for r in rows if r["chipset"] is None]
    nodata = [r for r in missing if r["spp_l1"] is None]
    assert len(missing) - len(nodata) == 5
    assert {r["session"] for r in nodata} == {"2020-05-29-US-MTV-2"} and len(nodata) == 2
    has(f"missing for {len(missing) - len(nodata)} device-runs")


def test_burst():
    d = json.loads((RUN / "session_2020-08-06-US-MTV-2.json").read_text())["Pixel4"]
    tr = d["err_traces"]
    big = [(t - tr["t0"], (e * e + n * n) ** 0.5) for t, e, n in tr["chipset"] if (e * e + n * n) ** 0.5 > 10]
    peak = max((e * e + n * n) ** 0.5 for _, e, n in tr["chipset"])
    has(f"more than 10 m off in\n  {len(big)} one-second samples between minutes "
        f"{round(big[0][0] / 60)} and {round(big[-1][0] / 60)}, peaking at {round(peak)} m")
    has(f"raw solution's RMS was {d['spp_l1']['horiz_rms']:.2f} m against {d['chipset']['horiz_rms']:.2f} m for the\n  phone's fix")
