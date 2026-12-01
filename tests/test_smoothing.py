"""Hatch filter and code-carrier statistics on synthetic data with known noise."""
import math
import random

import pytest

from phonegnss.analysis import code_carrier_step_rms, error_stats, hatch_smooth

LAM1 = 299792458.0 / 1575.42e6


def series(n=300, noise=1.0, drift=40.0, sats=8, seed=3, slip_at=None, in_cycles=False):
    rng = random.Random(seed)
    out, truth = [], []
    for k in range(n):
        t = float(k)
        sats_k, tr = {}, {}
        for s in range(sats):
            rho = 2.0e7 + 500.0 * s + (100.0 + 30 * s) * k
            pr = rho + drift * k + rng.gauss(0.0, noise)
            car = rho + 1234.5 * s + (7.0 if slip_at is not None and k >= slip_at and s == 0 else 0.0)
            if in_cycles:
                car /= LAM1
            slip = slip_at is not None and k == slip_at and s == 0
            sats_k[f"G{s:02d}"] = (pr, car, 40.0, slip)
            tr[f"G{s:02d}"] = rho + drift * k
        out.append((t, sats_k))
        truth.append(tr)
    return out, truth


def _err(smoothed, truth, start=150):
    """RMS error after removing the per-epoch mean over satellites.

    A shift shared by every satellite in an epoch is absorbed by the receiver
    clock in the position solution, so only the differences matter.
    """
    e = []
    for k, ep in enumerate(smoothed):
        if k < start:
            continue
        d = [v[0] - truth[k][s] for s, v in ep.items()]
        m = sum(d) / len(d)
        e += [x - m for x in d]
    return math.sqrt(sum(x * x for x in e) / len(e))


def test_smoothing_reduces_noise_with_clock_drift():
    s, truth = series()
    st = {}
    out = hatch_smooth(s, window=100, stats=st)
    assert _err(out, truth) < 0.25  # raw code noise is 1 m
    assert st["reset"] == 8 and st["smoothed"] == 8 * 299


def test_carrier_in_cycles_defeats_the_filter():
    """The v0.1 failure mode: cycles treated as metres reset every satellite at every epoch."""
    s, truth = series(in_cycles=True)
    st = {}
    out = hatch_smooth(s, stats=st)
    assert st["smoothed"] == 0
    assert _err(out, truth) == pytest.approx(1.0 * math.sqrt(7 / 8), abs=0.15)


def test_loss_of_lock_resets_one_satellite():
    s, truth = series(slip_at=200)
    st = {}
    out = hatch_smooth(s, stats=st)
    assert st["reset"] == 8 + 1
    assert abs(out[-1]["G00"][0] - truth[-1]["G00"]) < 1.0


def test_code_carrier_step_rms_estimates_noise():
    s, _ = series(noise=2.0)
    assert code_carrier_step_rms(s) == pytest.approx(2.0 * math.sqrt(2.0), rel=0.1)


def test_error_stats():
    st = error_stats([(3.0, 4.0, 1.0), (0.0, 0.0, -2.0)])
    assert st["n"] == 2 and st["horiz_max"] == 5.0
    assert st["horiz_rms"] == pytest.approx(math.sqrt(12.5))
    assert error_stats([]) is None
