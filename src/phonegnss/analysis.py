"""Carrier smoothing (Hatch filter) and error statistics."""


import math
import statistics


def hatch_smooth(series, window=100, max_gap=10.0, slip_threshold=30.0, stats=None):
    """Carrier-smooth pseudoranges with a Hatch filter.

    series: list of (t, {sat: (pr_m, carrier_m, cn0[, slip])}) in time order.
    Carrier phase must already be in metres (see phonegnss.signals.pick).
    slip is an optional loss-of-lock flag from the RINEX LLI digit.

    Phones can report pseudorange and accumulated delta range with different
    receiver-clock handling, which shows up as the same code-minus-carrier
    step on every satellite in an epoch. That common step is estimated as the
    median over satellites and added back during propagation, so it acts like
    a clock term instead of looking like a cycle slip. Satellites whose own
    code-minus-carrier step differs from the median by more than
    slip_threshold metres, or that carry a loss-of-lock flag, are reset.

    Returns a list of {sat: (smoothed_pr, cn0)} aligned with series. If a
    dict is passed as stats, it is filled with counts of smoothed and reset
    observations.
    """
    out = []
    prev = {}  # sat -> (t, raw_pr, smoothed_pr, carrier_m, count)
    n_smooth = n_reset = n_code_only = 0
    for t, sats in series:
        steps = {}
        for sat, obs in sats.items():
            pr, car = obs[0], obs[1]
            last = prev.get(sat)
            if pr is None or car is None or last is None:
                continue
            t0, p0, _s0, c0, _k = last
            if 0.0 < t - t0 <= max_gap:
                steps[sat] = (pr - p0) - (car - c0)
        common = statistics.median(steps.values()) if len(steps) >= 3 else None
        cur = {}
        for sat, obs in sats.items():
            pr, car, cn0 = obs[0], obs[1], obs[2]
            slip = len(obs) > 3 and bool(obs[3])
            if pr is None:
                continue
            if car is None:
                cur[sat] = (pr, cn0)
                prev.pop(sat, None)
                n_code_only += 1
                continue
            last = prev.get(sat)
            ok = (
                last is not None
                and common is not None
                and sat in steps
                and not slip
                and abs(steps[sat] - common) <= slip_threshold
            )
            if ok:
                _t0, _p0, s0, c0, k = last
                k = min(k + 1, window)
                smooth = pr / k + (k - 1) / k * (s0 + (car - c0) + common)
                n_smooth += 1
            else:
                k = 1
                smooth = pr
                n_reset += 1
            cur[sat] = (smooth, cn0)
            prev[sat] = (t, pr, smooth, car, k)
        for sat in list(prev):
            if sat not in sats:
                del prev[sat]
        out.append(cur)
    if stats is not None:
        stats.update({"smoothed": n_smooth, "reset": n_reset, "code_only": n_code_only})
    return out


def code_carrier_step_rms(series, max_gap=10.0, clip=50.0):
    """RMS of epoch-to-epoch code-minus-carrier steps after removing the common step.

    A proxy for code noise plus fast multipath in metres; it does not see
    slowly varying multipath. series as for hatch_smooth (carrier in metres).
    """
    prev = {}
    vals = []
    for t, sats in series:
        steps = {}
        for sat, obs in sats.items():
            pr, car = obs[0], obs[1]
            if pr is None or car is None:
                prev.pop(sat, None)
                continue
            last = prev.get(sat)
            if last is not None and 0.0 < t - last[0] <= max_gap and not (len(obs) > 3 and obs[3]):
                steps[sat] = (pr - last[1]) - (car - last[2])
            prev[sat] = (t, pr, car)
        if len(steps) >= 3:
            m = statistics.median(steps.values())
            vals.extend(v - m for v in steps.values() if abs(v - m) < clip)
    if not vals:
        return None
    return math.sqrt(sum(v * v for v in vals) / len(vals))


def error_stats(errors_enu):
    """Horizontal and vertical statistics from a list of (e, n, u) errors."""
    if not errors_enu:
        return None
    horiz = sorted(math.hypot(e, n) for e, n, u in errors_enu)
    vert = sorted(abs(u) for e, n, u in errors_enu)

    def pct(vals, p):
        k = min(len(vals) - 1, max(0, int(round(p * (len(vals) - 1)))))
        return vals[k]

    return {
        "n": len(errors_enu),
        "horiz_rms": math.sqrt(sum(h * h for h in horiz) / len(horiz)),
        "horiz_median": pct(horiz, 0.5),
        "horiz_p68": pct(horiz, 0.68),
        "horiz_p95": pct(horiz, 0.95),
        "horiz_max": horiz[-1],
        "vert_rms": math.sqrt(sum(v * v for v in vert) / len(vert)),
        "vert_median": pct(vert, 0.5),
        "vert_p95": pct(vert, 0.95),
    }
