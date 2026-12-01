"""Everything the dashboards show, read from the results folder.

No result number is written into the dashboards by hand: each value is
computed here from a results file, and `sourced()` records which file and
field it came from so the page can show its provenance.
"""

import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RESULTS = os.path.join(ROOT, "results")
BURST = ("2020-08-06-US-MTV-2", "Pixel4")
GALILEO_DAY = "2020-06-05-US-MTV-1"

SHORT_LABELS = {
    "Pixel4": "Pixel 4",
    "Pixel4XL": "Pixel 4 XL",
    "Pixel4XLModded": "Pixel 4 XL mod",
    "Mi8": "Mi 8",
}

DEVICE_LABELS = {
    "Pixel4": "Pixel 4",
    "Pixel4XL": "Pixel 4 XL",
    "Pixel4XLModded": "Pixel 4 XL (modded antenna)",
    "Mi8": "Xiaomi Mi 8",
}

# Defects found in the v0.1 code and which published v0.1 numbers they touch.
AUDIT = [
    {
        "id": "A1",
        "what": "Carrier phase used in cycles as if it were metres",
        "effect": "The Hatch filter reset on every epoch, so the smoothed solution was the raw "
                  "solution; the code-minus-carrier multipath proxy and the ionosphere-free "
                  "carrier were not meaningful.",
        "affects": ["smoothed", "iono_free", "cmc"],
        "evidence": "tests/test_obs.py: on a real Pixel 6 RINEX file the carrier changes by "
                    "the Doppler count in cycles, not in metres.",
    },
    {
        "id": "A2",
        "what": "GPS group delay (TGD) read from the wrong column",
        "effect": "The SV-health field was used instead, so TGD (several nanoseconds, a metre "
                  "or more of range) was never applied, and unhealthy satellites were dropped only "
                  "by accident.",
        "affects": ["spp_l1"],
        "evidence": "tests/test_nav.py checks both columns against the RINEX 3.04 layout and the "
                    "broadcast clocks against CODE precise clocks.",
    },
    {
        "id": "A3",
        "what": "Galileo group delay ignored, health word misused",
        "effect": "The E1 group delay was never applied. As for GPS, the health word stood in for "
                  "the delay, so any non-zero health bit dropped the satellite, including bits that "
                  "only concern the E5 signals the solution does not use.",
        "affects": ["spp_l1", "galileo"],
        "evidence": "tests/test_nav.py",
    },
    {
        "id": "A4",
        "what": "Klobuchar model broken and never used",
        "effect": "The function referenced an undefined variable and mixed hours with seconds; "
                  "the solver was always called without it. The README said the coefficients "
                  "were unavailable, which is true for the merged BKG file but not for the IGS "
                  "GPS broadcast file of the same day.",
        "affects": ["spp_l1"],
        "evidence": "tests/test_geodesy.py reproduces RTKLIB's published test values to 1e-8 m.",
    },
    {
        "id": "A5",
        "what": "Transmit time ignored the satellite clock",
        "effect": "Satellite positions were evaluated up to about a millisecond off, a few metres "
                  "along the orbit.",
        "affects": ["spp_l1"],
        "evidence": "tests/test_spp.py recovers a synthetic receiver to a few millimetres.",
    },
    {
        "id": "A6",
        "what": "Epochs without Galileo satellites could not be solved",
        "effect": "The Galileo clock column was empty, the normal matrix was singular and the "
                  "epoch was dropped.",
        "affects": ["fix_rate"],
        "evidence": "tests/test_spp.py solves GPS-only epochs.",
    },
]

PREREG = [
    ("P1", "The Klobuchar model helps"),
    ("P2", "Carrier smoothing now works"),
    ("P3", "The phone's own fix stays ahead"),
    ("P4", "Galileo helps overall"),
    ("P5", "The 2020-06-05 Galileo anomaly was a processing defect"),
]


def sourced(value, file, path):
    return {"value": value, "source": f"{file} :: {path}"}


def _load(rel):
    with open(os.path.join(RESULTS, rel)) as fh:
        return json.load(fh)


def _exists(rel):
    return os.path.exists(os.path.join(RESULTS, rel))


def _umedian(vals):
    vals = sorted(v for v in vals if v is not None)
    return vals[len(vals) // 2] if vals else None


def readme_audit(s1, galileo):
    """A7: README claims of v0.1 next to the values recomputed from the result files."""
    fix = s1["fix_rate_l1"]
    return {
        "id": "A7",
        "what": "README numbers that did not match the result files",
        "effect": (f"'39 drives' were {s1['n_sessions']} drives and {s1['n_device_runs']} device-runs; "
                   f"'53,983 matched pairs' included runs with no valid comparison "
                   f"({s1['matched']['pairs']:,} in the {s1['matched']['runs']} comparable runs); "
                   f"availability '99.7-100%' was {fix['min'] * 100:.1f}-{fix['max'] * 100:.0f}%; "
                   f"Galileo helped in '9 of 11' runs, in fact {galileo['n_better']} of {galileo['n_runs']}."),
        "affects": ["readme"],
        "evidence": "tests/test_results.py recomputes every README number from the result files.",
    }


def evaluate_prereg(summary):
    """Status of P1-P5 for a v0.2 summary (None means the run has not happened)."""
    out = []
    if summary is None:
        return [{"id": i, "title": t, "status": "pending", "detail": "results/v0.2 not present yet"}
                for i, t in PREREG]
    env = summary["by_environment"].get("open", {})
    rows = summary["sessions"]

    def med(m):
        return (env.get(m) or {}).get("median")

    # P1
    all_klob = all(r.get("klobuchar") for r in rows)
    a, b = med("spp_l1"), med("spp_l1_noiono")
    if not all_klob:
        p1 = ("not evaluable", "Klobuchar coefficients were missing for some runs")
    else:
        p1 = ("pass" if a < b else "fail", f"open-sky median {a:.3f} m with Klobuchar vs {b:.3f} m without")
    # P2
    frac = _umedian([r.get("hatch_smoothed_fraction") for r in rows])
    s, l1 = med("smoothed"), med("spp_l1")
    ok2 = frac is not None and frac >= 0.5 and s is not None and s <= l1
    p2 = ("pass" if ok2 else "fail", f"median smoothed fraction {frac:.3f}; open-sky median {s:.3f} m vs {l1:.3f} m")
    # P3
    m = summary["matched"]
    p3 = ("pass" if m["chipset_median_rms"] < m["spp_l1_median_rms"] else "fail",
          f"matched median chipset {m['chipset_median_rms']:.3f} m vs raw {m['spp_l1_median_rms']:.3f} m")
    # P4
    g = _umedian([r.get("spp_l1") for r in rows])
    go = _umedian([r.get("spp_l1_gps") for r in rows])
    p4 = ("pass" if g <= go else "fail", f"median {g:.3f} m GPS+Galileo vs {go:.3f} m GPS only")
    # P5
    day = [r for r in rows if r["session"] == GALILEO_DAY and r.get("spp_l1") and r.get("spp_l1_gps")]
    better = sum(1 for r in day if r["spp_l1"] <= r["spp_l1_gps"])
    p5 = ("pass" if len(day) == 3 and better >= 2 else "fail",
          f"GPS+Galileo not worse on {better} of {len(day)} phones")
    for (i, t), (status, detail) in zip(PREREG, (p1, p2, p3, p4, p5)):
        out.append({"id": i, "title": t, "status": status, "detail": detail})
    return out


def _downsample(rows, step):
    return rows[::step]


def load():
    s1 = _load("v0.1/summary.json")
    f1 = "results/v0.1/summary.json"
    env = s1["by_environment"]

    v02 = _load("v0.2/summary.json") if _exists("v0.2/summary.json") else None
    hs, hf = (v02, "results/v0.2/summary.json") if v02 else (s1, f1)
    henv = hs["by_environment"]
    headline = {}
    for e in ("open", "urban"):
        for m in ("chipset", "spp_l1"):
            st = henv[e][m]
            headline[f"{e}_{m}"] = sourced(round(st["median"], 2), hf, f"by_environment.{e}.{m}.median")
            headline[f"{e}_{m}_n"] = sourced(st["n"], hf, f"by_environment.{e}.{m}.n")

    m = s1["matched"]
    matched = {k: sourced(v, f1, f"matched.{k}") for k, v in m.items()}

    runs = []
    for r in s1["sessions"]:
        runs.append({
            "session": r["session"],
            "date": r["session"][:10],
            "drive": r["session"][11:],
            "device": r["device"],
            "device_label": DEVICE_LABELS.get(r["device"], r["device"]),
            "short": SHORT_LABELS.get(r["device"], r["device"]),
            "env": r["env"],
            "chipset": r["chipset"],
            "spp_l1": r["spp_l1"],
            "smoothed": r["smoothed"],
            "iono_free": r["iono_free"],
            "matched_n": r.get("matched_n", 0),
            "matched_chipset": r.get("matched_chipset_rms"),
            "matched_spp": r.get("matched_spp_l1_rms"),
            "fix_rate": r.get("fix_rate_l1"),
            "sats_l1": r.get("median_sats_l1"),
            "sats_if": r.get("median_sats_if"),
        })

    # time series for the chipset degradation burst
    sess = _load(f"v0.1/session_{BURST[0]}.json")[BURST[1]]
    tr = sess["err_traces"]
    t0 = tr["t0"]

    def series(key):
        return [[round(t - t0, 1), round((e * e + n * n) ** 0.5, 2)] for t, e, n in tr[key]]

    chip_series = series("chipset")
    spp_series = series("spp_l1")
    step = max(1, len(spp_series) // 900)
    burst = {
        "session": BURST[0],
        "device": DEVICE_LABELS[BURST[1]],
        "chipset": _downsample(chip_series, step),
        "spp_l1": _downsample(spp_series, step),
        "chipset_max": sourced(max(v for _, v in chip_series), f"results/v0.1/session_{BURST[0]}.json",
                               f"{BURST[1]}.err_traces.chipset (max horizontal)"),
        "spp_rms": sourced(round(sess["spp_l1"]["horiz_rms"], 2), f"results/v0.1/session_{BURST[0]}.json",
                           f"{BURST[1]}.spp_l1.horiz_rms"),
        "chipset_rms": sourced(round(sess["chipset"]["horiz_rms"], 2), f"results/v0.1/session_{BURST[0]}.json",
                               f"{BURST[1]}.chipset.horiz_rms"),
    }

    # GPS only vs GPS + Galileo on the v0.1 subset
    g = _load("v0.1/gps_only_subset.json")
    idx = {(r["session"], r["device"]): r for r in s1["sessions"]}
    gal = []
    for key, v in g.items():
        ses, dev = key.split("/")
        gal.append({"session": ses, "device": dev, "device_label": DEVICE_LABELS.get(dev, dev),
                    "short": SHORT_LABELS.get(dev, dev),
                    "gps": round(v["gps_only_rms"], 2), "gps_gal": round(idx[(ses, dev)]["spp_l1"], 2)})
    gal.sort(key=lambda r: (r["session"], r["device"]))
    galileo = {
        "runs": gal,
        "n_runs": len(gal),
        "n_sessions": len({r["session"] for r in gal}),
        "median_gps": sourced(_umedian([r["gps"] for r in gal]), "results/v0.1/gps_only_subset.json",
                              "upper median of gps_only_rms"),
        "median_gps_gal": sourced(_umedian([r["gps_gal"] for r in gal]), f1,
                                  "upper median of spp_l1 over the subset runs"),
        "n_better": sum(1 for r in gal if r["gps_gal"] < r["gps"]),
        "worse_day": sorted({r["session"] for r in gal if r["gps_gal"] >= r["gps"]}),
    }

    comparison = None
    if v02:
        comparison = []
        for e in ("open", "urban"):
            for meth in ("chipset", "spp_l1", "smoothed", "iono_free"):
                a = (env.get(e, {}).get(meth) or {}).get("median")
                b = (v02["by_environment"].get(e, {}).get(meth) or {}).get("median")
                comparison.append({"env": e, "method": meth, "v01": a, "v02": b})

    fix = s1["fix_rate_l1"]
    return {
        "title": "Smartphone GNSS accuracy against survey-grade truth",
        "counts": {
            "sessions": sourced(s1["n_sessions"], f1, "n_sessions"),
            "device_runs": sourced(s1["n_device_runs"], f1, "n_device_runs"),
            "devices": sorted({DEVICE_LABELS.get(r["device"], r["device"]) for r in s1["sessions"]}),
        },
        "headline": headline,
        "matched": matched,
        "fix_rate": {"min": sourced(round(fix["min"] * 100, 1), f1, "fix_rate_l1.min"),
                     "max": sourced(round(fix["max"] * 100, 1), f1, "fix_rate_l1.max")},
        "runs": runs,
        "burst": burst,
        "galileo": galileo,
        "audit": AUDIT + [readme_audit(s1, galileo)],
        "prereg": evaluate_prereg(v02),
        "v02_present": v02 is not None,
        "comparison": comparison,
        "repo": "https://github.com/ayatfakhry/phone-gnss-accuracy",
    }
