#!/usr/bin/env python3
"""Merge per-session JSON files of one run into summary.json.

Pools per-run horizontal RMS values by device, by environment (MTV open sky,
SF urban) and by method, and pools the matched-timestamp comparison.

Usage: python3 scripts/merge.py [RUN_DIR]     (default results/v0.2)

Medians follow one convention everywhere in this project: the upper median,
sorted(values)[n // 2], so that every reported median is an actual run value.
"""
import json
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
METHODS = ["chipset", "spp_l1", "spp_l1_noiono", "spp_l1_gps", "smoothed", "iono_free"]


def key_stats(vals):
    if not vals:
        return None
    s = sorted(vals)
    n = len(s)
    return {"n": n, "median": round(s[n // 2], 3),
            "p68": round(s[int(n * 0.68)], 3), "p95": round(s[int(n * 0.95)], 3),
            "min": round(s[0], 3), "max": round(s[-1], 3)}


def environment(session):
    return "urban" if "-SF-" in session else "open"


def merge(sessions):
    by_dev = defaultdict(lambda: defaultdict(list))
    by_env = defaultdict(lambda: defaultdict(list))
    rows = []
    versions = set()
    matched = {"pairs": 0, "runs": 0, "chipset_rms": [], "spp_rms": [],
               "chipset_p95": [], "spp_p95": []}
    for sess, devs in sessions:
        env = environment(sess)
        for dev, r in devs.items():
            versions.add((r.get("config") or {}).get("pipeline_version", "0.1.0"))
            row = {"session": sess, "device": dev, "env": env}
            for m in METHODS:
                st = r.get(m) or {}
                row[m] = st.get("horiz_rms")
                row[m + "_p95"] = st.get("horiz_p95")
                if st.get("horiz_rms") is not None:
                    by_dev[dev][m].append(st["horiz_rms"])
                    by_env[env][m].append(st["horiz_rms"])
            row["n_chipset"] = (r.get("chipset") or {}).get("n")
            row["fix_rate_l1"] = r.get("fix_rate_l1")
            row["epochs"] = r.get("n_epochs")
            row["median_sats_l1"] = r.get("n_sats_l1_median")
            row["median_sats_if"] = r.get("n_sats_if_median")
            row["klobuchar"] = (r.get("config") or {}).get("klobuchar", False)
            h = r.get("hatch_l1") or {}
            tot = (h.get("smoothed") or 0) + (h.get("reset") or 0)
            row["hatch_smoothed_fraction"] = round(h["smoothed"] / tot, 4) if tot else None
            m = r.get("matched") or {}
            if m.get("chipset") and m.get("spp_l1"):
                row["matched_n"] = m["n"]
                row["matched_chipset_rms"] = m["chipset"]["horiz_rms"]
                row["matched_spp_l1_rms"] = m["spp_l1"]["horiz_rms"]
                matched["pairs"] += m["n"]
                matched["runs"] += 1
                matched["chipset_rms"].append(m["chipset"]["horiz_rms"])
                matched["spp_rms"].append(m["spp_l1"]["horiz_rms"])
                matched["chipset_p95"].append(m["chipset"]["horiz_p95"])
                matched["spp_p95"].append(m["spp_l1"]["horiz_p95"])
            else:
                row["matched_n"] = 0
            rows.append(row)

    def med(v):
        return round(sorted(v)[len(v) // 2], 3) if v else None

    fix = [r["fix_rate_l1"] for r in rows if r["fix_rate_l1"] is not None]
    return {
        "note": "per-cell = horizontal-position-error RMS in metres, one value per "
                "(session, device); truth = NovAtel SPAN 10 Hz; medians are upper medians",
        "pipeline_versions": sorted(versions),
        "n_sessions": len({r["session"] for r in rows}),
        "n_device_runs": len(rows),
        "sessions": sorted(rows, key=lambda r: (r["session"], r["device"])),
        "by_device": {d: {m: key_stats(v) for m, v in mm.items()} for d, mm in sorted(by_dev.items())},
        "by_environment": {e: {m: key_stats(v) for m, v in mm.items()} for e, mm in sorted(by_env.items())},
        "matched": {
            "pairs": matched["pairs"],
            "runs": matched["runs"],
            "chipset_median_rms": med(matched["chipset_rms"]),
            "chipset_median_p95": med(matched["chipset_p95"]),
            "spp_l1_median_rms": med(matched["spp_rms"]),
            "spp_l1_median_p95": med(matched["spp_p95"]),
        },
        "fix_rate_l1": {"min": min(fix) if fix else None, "max": max(fix) if fix else None},
    }


def load_run(run_dir):
    sessions = []
    for f in sorted(os.listdir(run_dir)):
        if f.startswith("session_") and f.endswith(".json"):
            with open(os.path.join(run_dir, f)) as fh:
                sessions.append((f[len("session_"):-len(".json")], json.load(fh)))
    return sessions


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    run_dir = argv[0] if argv else os.path.join(HERE, "..", "results", "v0.2")
    summary = merge(load_run(run_dir))
    out = os.path.join(run_dir, "summary.json")
    with open(out, "w") as fh:
        json.dump(summary, fh, indent=1)
    print(f"{summary['n_device_runs']} device-runs from {summary['n_sessions']} sessions -> {out}")


if __name__ == "__main__":
    main()
