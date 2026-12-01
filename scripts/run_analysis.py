"""Run the accuracy analysis over the dataset sessions.

For every session folder and device, computes horizontal and vertical error
statistics against the NovAtel SPAN reference for these processing levels:

  chipset        the phone's own NMEA fix, as recorded
  spp_l1         weighted least squares on raw L1/E1 pseudoranges, GPS+Galileo,
                 Saastamoinen troposphere, Klobuchar ionosphere when available
  spp_l1_noiono  the same without the ionosphere model (ablation)
  spp_l1_gps     the same as spp_l1 with GPS satellites only (ablation)
  smoothed       spp_l1 after Hatch carrier smoothing (100 s window)
  iono_free      L1+L5 / E1+E5a ionosphere-free combination, carrier-smoothed

Writes one JSON file per session to the output folder (default results/v0.2).

Usage:
  python3 scripts/run_analysis.py --data-root PATH/TO/train --brdc-dir PATH/TO/brdc \
      [--iono-nav 'PATH/brdc{doy:03d}0.20n'] [--sessions NAME ...]
"""

import argparse
import bisect
import glob
import gzip
import json
import math
import os
import pickle
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from phonegnss import __version__, geodesy, nmea, rinex_nav, rinex_obs, signals, spp  # noqa: E402
from phonegnss.analysis import code_carrier_step_rms, error_stats, hatch_smooth  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
LEAP = 18  # GPS minus UTC in 2020
CN0_MIN = 22.0
MATCH_TOL_S = 0.75
TRACE_SESSIONS = ("2020-05-14-US-MTV-1", "2020-08-06-US-MTV-2")


def doy_of(date_str):
    import datetime

    y, mo, d = (int(v) for v in date_str.split("-"))
    return (datetime.date(y, mo, d) - datetime.date(y, 1, 1)).days + 1


def _open_text(path):
    if path.endswith(".gz"):
        return gzip.open(path, "rt", errors="replace")
    return open(path, "r", errors="replace")


def _read_nav_any(path, cache_dir):
    """read_nav on a plain or gzipped file (gzipped files are expanded once into cache_dir)."""
    if not path.endswith(".gz"):
        return rinex_nav.read_nav(path)
    os.makedirs(cache_dir, exist_ok=True)
    plain = os.path.join(cache_dir, os.path.basename(path)[:-3])
    if not os.path.exists(plain):
        with _open_text(path) as fh, open(plain, "w") as out:
            out.write(fh.read())
    return rinex_nav.read_nav(plain)


class NavSource:
    """Broadcast ephemerides per day plus the Klobuchar coefficients and where they came from."""

    def __init__(self, brdc_dir, iono_pattern, cache_dir, year=2020):
        self.brdc_dir = brdc_dir
        self.iono_pattern = iono_pattern
        self.cache_dir = cache_dir
        self.year = year
        self._days = {}

    def _day(self, doy):
        if doy not in self._days:
            hits = sorted(glob.glob(os.path.join(self.brdc_dir, f"*{self.year}{doy:03d}0000_01D_*N.rnx*")))
            hits += sorted(glob.glob(os.path.join(self.brdc_dir, f"brdc{doy:03d}0.{self.year % 100:02d}n*")))
            if not hits:
                self._days[doy] = (None, None, None)
            else:
                ephs, iono = _read_nav_any(hits[0], self.cache_dir)
                self._days[doy] = (ephs, iono, os.path.basename(hits[0]))
        return self._days[doy]

    def iono_for(self, doy):
        """(coefficients, source label) for the session day, or (None, reason)."""
        _e, iono, name = self._day(doy)
        if iono:
            return iono, name
        if self.iono_pattern:
            path = self.iono_pattern.format(doy=doy, year=self.year, yy=self.year % 100)
            for cand in (path, path + ".gz"):
                if os.path.exists(cand):
                    if cand.endswith(".gz"):
                        os.makedirs(self.cache_dir, exist_ok=True)
                        plain = os.path.join(self.cache_dir, os.path.basename(cand)[:-3])
                        if not os.path.exists(plain):
                            with _open_text(cand) as fh, open(plain, "w") as out:
                                out.write(fh.read())
                        cand = plain
                    coeffs = rinex_nav.read_iono(cand)
                    if coeffs:
                        return coeffs, os.path.basename(cand)
        return None, "no Klobuchar coefficients found"

    def ephemerides(self, doy):
        """Merged ephemerides for the session day and the next (sessions can cross midnight)."""
        merged = {}
        for dd in (doy, doy + 1):
            ephs = self._day(dd)[0]
            if ephs:
                for key, lst in ephs.items():
                    merged.setdefault(key, []).extend(lst)
        return merged or None


def nmea_date(path, obs_first_t_gps):
    """Date of a NMEA file from its first RMC sentence (ddmmyy), falling back
    to the day of the first RINEX epoch."""
    import datetime

    with open(path, "r", errors="replace") as fh:
        for line in fh:
            if len(line) > 20 and line[3:6] == "RMC":
                parts = line.strip().split(",")
                if len(parts) > 9 and len(parts[9]) == 6:
                    dd, mm, yy = int(parts[9][0:2]), int(parts[9][2:4]), int(parts[9][4:6])
                    return (2000 + yy, mm, dd)
    utc = datetime.datetime(1980, 1, 6) + datetime.timedelta(seconds=obs_first_t_gps - LEAP)
    return (utc.year, utc.month, utc.day)


def ecef_track(fixes):
    return [(f.t, geodesy.lla_to_ecef(f.lat, f.lon, f.alt)) for f in fixes]


def interp(track, t):
    """Linear interpolation of a time-sorted ECEF track; None outside its span."""
    if not track or t < track[0][0] or t > track[-1][0]:
        return None
    lo, hi = 0, len(track) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if track[mid][0] <= t:
            lo = mid
        else:
            hi = mid
    t0, p0 = track[lo]
    t1, p1 = track[hi]
    if t1 == t0:
        return p0
    f = (t - t0) / (t1 - t0)
    return tuple(p0[i] + f * (p1[i] - p0[i]) for i in range(3))


def enu_errors(samples, ref_track, anchor_lla, gross=200.0):
    """ENU errors of an ECEF track against the reference; horizontal errors above `gross` are dropped."""
    lat, lon = anchor_lla[0], anchor_lla[1]
    errs = []
    for t, xyz in samples:
        ref = interp(ref_track, t)
        if ref is None:
            continue
        e, n, u = geodesy.ecef_to_enu(xyz[0] - ref[0], xyz[1] - ref[1], xyz[2] - ref[2], lat, lon)
        if math.hypot(e, n) < gross:
            errs.append((e, n, u))
    return errs


def epoch_inputs(ep, mode, systems=("G", "E")):
    """{sat: (pr_m, carrier_m, cn0, slip)} for one processing mode ("l1" or "if")."""
    out = {}
    for sat, obs in ep.sats.items():
        if sat[0] not in systems:
            continue
        l1 = signals.pick(obs, signals.L1_CODES)
        if l1 is None or (l1[2] or 0.0) < CN0_MIN:
            continue
        if mode == "l1":
            out[sat] = l1
        elif mode == "if":
            l5 = signals.pick(obs, signals.L5_CODES)
            if l5 is None:
                continue
            g = signals.GAMMA_15
            pr = (g * l1[0] - l5[0]) / (g - 1.0)
            car = None
            if l1[1] is not None and l5[1] is not None:
                car = (g * l1[1] - l5[1]) / (g - 1.0)
            cn0 = min(l1[2] or 0.0, l5[2] or 0.0)
            out[sat] = (pr, car, cn0, l1[3] or l5[3])
        else:
            raise ValueError(mode)
    return out


def solve_series(series, ephs, a0, iono=None, systems=spp.SYSTEMS):
    """Solve every epoch; series is a list of (t, {sat: (pr, ...)})."""
    track, nsats = [], []
    for t, sats in series:
        obs = {s: {"pr": v[0], "cn0": v[2]} for s, v in sats.items()
               if isinstance(v[0], float) and math.isfinite(v[0])}
        sol = spp.solve_epoch(t, obs, ephs, iono, a0, systems=systems)
        if sol:
            track.append((t, sol["xyz"]))
            nsats.append(sol["nsat"])
            a0 = sol["xyz"]
    return track, nsats


def _median(vals):
    return sorted(vals)[len(vals) // 2] if vals else None


def _matched(chipset_track, spp_track, ref_track, anchor):
    """Chipset fix times only, nearest SPP solution within MATCH_TOL_S, both against SPAN."""
    lt_t = [t for t, _ in spp_track]
    m_chip, m_spp, match_dt = [], [], []
    for t, cxyz in chipset_track:
        i = bisect.bisect_left(lt_t, t)
        best = None
        for j in (i - 1, i):
            if 0 <= j < len(spp_track):
                d = abs(spp_track[j][0] - t)
                if d <= MATCH_TOL_S and (best is None or d < best[0]):
                    best = (d, spp_track[j])
        if best is not None:
            match_dt.append(best[0])
            m_chip.append((t, cxyz))
            m_spp.append(best[1])
    chip = error_stats(enu_errors(m_chip, ref_track, anchor))
    sppst = error_stats(enu_errors(m_spp, ref_track, anchor))
    return {
        "n": len(m_chip) if chip and sppst else 0,
        "match_dt_median_s": round(_median(match_dt), 3) if match_dt else None,
        "tolerance_s": MATCH_TOL_S,
        "chipset": chip,
        "spp_l1": sppst,
    }


def _enu_list(track, ref_track, anchor, with_up=False):
    out = []
    for t, xyz in track:
        ref = interp(ref_track, t)
        if ref is None:
            continue
        e, n, u = geodesy.ecef_to_enu(xyz[0] - ref[0], xyz[1] - ref[1], xyz[2] - ref[2],
                                      anchor[0], anchor[1])
        row = [round(t, 1), round(e, 2), round(n, 2)]
        if with_up:
            row.append(round(u, 2))
        out.append(row)
    return out


def _load_epochs(obs_path, cache_dir, tag):
    cache = os.path.join(cache_dir, f"obs_{tag}.pkl") if cache_dir else None
    if cache and os.path.exists(cache):
        with open(cache, "rb") as fh:
            return pickle.load(fh)
    epochs = rinex_obs.read_obs(obs_path)
    if cache:
        os.makedirs(cache_dir, exist_ok=True)
        with open(cache, "wb") as fh:
            pickle.dump(epochs, fh)
    return epochs


def analyze_session(session_dir, nav, cache_dir=None, use_iono=True, keep_traces=False):
    name = os.path.basename(session_dir.rstrip("/"))
    doy = doy_of(name.split("-US-")[0])
    ephs = nav.ephemerides(doy)
    if ephs is None:
        print(f"  no broadcast ephemeris for day {doy}; skipped", flush=True)
        return None
    iono, iono_src = nav.iono_for(doy) if use_iono else (None, "disabled")
    results = {}
    devices = sorted({os.path.basename(p).split("_GnssLog.20o")[0]
                      for p in glob.glob(os.path.join(session_dir, "*_GnssLog.20o"))})
    for dev in devices:
        obs_path = os.path.join(session_dir, f"{dev}_GnssLog.20o")
        span_path = os.path.join(session_dir, f"SPAN_{dev}_10Hz.nmea")
        chip_path = os.path.join(session_dir, f"{dev}_chipset.nmea")
        if not os.path.exists(span_path):
            continue
        epochs = _load_epochs(obs_path, cache_dir, f"{name}_{dev}")
        if not epochs:
            continue
        t0_obs = epochs[0].t

        def read_nmea(path):
            if not os.path.exists(path):
                return []
            return nmea.read_gga(path, leap_seconds=LEAP, date=nmea_date(path, t0_obs))

        span = [f for f in read_nmea(span_path) if f.quality >= 1]
        if not span:
            continue
        ref_track = ecef_track(span)
        anchor = geodesy.ecef_to_lla(*ref_track[0][1])
        chipset_track = ecef_track([f for f in read_nmea(chip_path) if f.quality >= 1])
        a0 = chipset_track[0][1] if chipset_track else ref_track[0][1]

        l1_series = [(ep.t, epoch_inputs(ep, "l1")) for ep in epochs]
        if_series = [(ep.t, epoch_inputs(ep, "if")) for ep in epochs]
        hatch_l1, hatch_if = {}, {}
        l1_smooth = [(t, {s: (pr, None, cn0) for s, (pr, cn0) in m.items()})
                     for (t, _), m in zip(l1_series, hatch_smooth(l1_series, stats=hatch_l1))]
        if_smooth = [(t, {s: (pr, None, cn0) for s, (pr, cn0) in m.items()})
                     for (t, _), m in zip(if_series, hatch_smooth(if_series, stats=hatch_if))]

        l1_track, ns_l1 = solve_series(l1_series, ephs, a0, iono)
        noiono_track, _ = solve_series(l1_series, ephs, a0, None)
        gps_track, ns_gps = solve_series(l1_series, ephs, a0, iono, systems=("G",))
        sm_track, _ = solve_series(l1_smooth, ephs, a0, iono)
        if_track, ns_if = solve_series(if_smooth, ephs, a0, None)

        def st(track):
            return error_stats(enu_errors(track, ref_track, anchor))

        n_ep = max(len(l1_series), 1)
        entry = {
            "chipset": st(chipset_track),
            "spp_l1": st(l1_track),
            "spp_l1_noiono": st(noiono_track),
            "spp_l1_gps": st(gps_track),
            "smoothed": st(sm_track),
            "iono_free": st(if_track),
            "matched": _matched(chipset_track, l1_track, ref_track, anchor),
            "n_epochs": len(epochs),
            "n_sats_l1_median": _median(ns_l1),
            "n_sats_gps_median": _median(ns_gps),
            "n_sats_if_median": _median(ns_if),
            "span_quality_min": min(f.quality for f in span),
            "span_quality_max": max(f.quality for f in span),
            "fix_rate_l1": round(len(l1_track) / n_ep, 4),
            "fix_rate_gps": round(len(gps_track) / n_ep, 4),
            "hatch_l1": hatch_l1,
            "hatch_if": hatch_if,
            "cc_step_rms_gps": _r3(code_carrier_step_rms(
                [(t, {s: v for s, v in m.items() if s[0] == "G"}) for t, m in l1_series])),
            "cc_step_rms_gal": _r3(code_carrier_step_rms(
                [(t, {s: v for s, v in m.items() if s[0] == "E"}) for t, m in l1_series])),
            "config": {
                "pipeline_version": __version__,
                "klobuchar": bool(iono),
                "klobuchar_source": iono_src,
                "cn0_min": CN0_MIN,
                "elevation_mask_deg": 10.0,
                "hatch_window": 100,
            },
            "err_traces": {
                "t0": ref_track[0][0],
                "chipset": _enu_list(chipset_track, ref_track, anchor),
                "spp_l1": _enu_list(l1_track, ref_track, anchor),
            },
        }
        if keep_traces:
            entry["traces"] = {
                "t0": ref_track[0][0],
                "anchor": [anchor[0], anchor[1]],
                **{k: _enu_list(tr, ref_track, anchor, with_up=True) for k, tr in (
                    ("chipset", chipset_track), ("spp_l1", l1_track),
                    ("smoothed", sm_track), ("iono_free", if_track))},
            }
        results[dev] = entry

        def fmt(k):
            v = entry[k]
            return f"{v['horiz_rms']:.2f}" if v else "  -  "

        print(f"  {dev}: chipset {fmt('chipset')} | l1 {fmt('spp_l1')} | no-iono {fmt('spp_l1_noiono')}"
              f" | gps {fmt('spp_l1_gps')} | sm {fmt('smoothed')} | if {fmt('iono_free')} m", flush=True)
    return results


def _r3(v):
    return None if v is None else round(v, 3)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data-root", default=os.environ.get("PHONEGNSS_DATA"),
                    help="folder that holds the session folders (env PHONEGNSS_DATA)")
    ap.add_argument("--brdc-dir", default=os.environ.get("PHONEGNSS_BRDC"),
                    help="folder with daily broadcast navigation files (env PHONEGNSS_BRDC)")
    ap.add_argument("--iono-nav", default=os.environ.get("PHONEGNSS_IONO_NAV"),
                    help="path pattern of a nav file with Klobuchar coefficients, e.g. "
                         "'/data/brdc/brdc{doy:03d}0.20n', used when the merged file has none")
    ap.add_argument("--out", default=os.path.join(HERE, "..", "results", "v0.2"))
    ap.add_argument("--cache-dir", default=os.path.join(HERE, "..", ".cache"))
    ap.add_argument("--sessions", nargs="*", help="session folder names (default: all)")
    ap.add_argument("--no-iono", action="store_true", help="disable the Klobuchar model")
    args = ap.parse_args(argv)
    if not args.data_root or not args.brdc_dir:
        ap.error("--data-root and --brdc-dir are required (or set PHONEGNSS_DATA / PHONEGNSS_BRDC)")

    nav = NavSource(args.brdc_dir, args.iono_nav, args.cache_dir)
    sessions = sorted(glob.glob(os.path.join(args.data_root, "20*-US-*")))
    if args.sessions:
        sessions = [s for s in sessions if os.path.basename(s) in set(args.sessions)]
    os.makedirs(args.out, exist_ok=True)
    for sdir in sessions:
        name = os.path.basename(sdir)
        print(f"session {name}", flush=True)
        res = analyze_session(sdir, nav, args.cache_dir, use_iono=not args.no_iono,
                              keep_traces=name in TRACE_SESSIONS)
        if res:
            path = os.path.join(args.out, f"session_{name}.json")
            with open(path, "w") as fh:
                json.dump(res, fh)
            print(f"  wrote {path}", flush=True)


if __name__ == "__main__":
    main()
