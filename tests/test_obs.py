"""RINEX observation reader and carrier units, on a real Pixel 6 recording."""
import os
import statistics

import pytest

from phonegnss import rinex_obs, signals

OBS = os.path.join(os.path.dirname(__file__), "fixtures", "pixel6.23o")


@pytest.fixture(scope="module")
def epochs():
    return rinex_obs.read_obs(OBS)


def test_reads_all_epochs(epochs):
    assert len(epochs) == 48
    assert all(len(ep.sats) >= 4 for ep in epochs)
    assert all(b.t > a.t for a, b in zip(epochs, epochs[1:]))


def test_carrier_is_in_cycles(epochs):
    """The carrier advances by the Doppler count in cycles per second, not by a range rate in metres.
    v0.1 treated these values as metres."""
    ratios = []
    for a, b in zip(epochs, epochs[1:]):
        dt = b.t - a.t
        for sat, ob in b.sats.items():
            oa = a.sats.get(sat)
            if oa and oa.get("L1C") and ob.get("L1C") and ob.get("D1C") and abs(ob["D1C"]) > 100:
                ratios.append(((ob["L1C"] - oa["L1C"]) / dt) / -ob["D1C"])
    assert len(ratios) > 50
    assert statistics.median(ratios) == pytest.approx(1.0, abs=0.02)


def test_converted_carrier_tracks_code(epochs):
    """In metres, code and carrier steps agree once the common receiver-clock step is removed."""
    resid, raw = [], []
    for a, b in zip(epochs, epochs[1:]):
        steps, raw_steps = {}, {}
        for sat, ob in b.sats.items():
            oa = a.sats.get(sat)
            pa, pb = (signals.pick(o, signals.L1_CODES) if o else None for o in (oa, ob))
            if pa and pb and pa[1] and pb[1]:
                steps[sat] = (pb[0] - pa[0]) - (pb[1] - pa[1])
                raw_steps[sat] = (pb[0] - pa[0]) - (ob["L1C"] - oa["L1C"])
        if len(steps) >= 3:
            m = statistics.median(steps.values())
            resid += [abs(v - m) for v in steps.values()]
            mr = statistics.median(raw_steps.values())
            raw += [abs(v - mr) for v in raw_steps.values()]
    assert statistics.median(resid) < 10.0
    assert statistics.median(raw) > 10 * statistics.median(resid)


def test_pick_prefers_listed_codes_and_converts():
    obs = {"C5Q": 2.1e7, "L5Q": 1.0e6, "S5Q": 30.0, "LLI5Q": 1.0}
    pr, car, cn0, slip = signals.pick(obs, signals.L5_CODES)
    assert pr == 2.1e7 and car == pytest.approx(1.0e6 * signals.LAMBDA_L5) and cn0 == 30.0 and slip
    assert signals.pick({"C1C": 0.0}, signals.L1_CODES) is None
    assert signals.pick({"C1C": 2.0e7, "L1C": 0.0}, signals.L1_CODES)[1] is None


def test_loss_of_lock_flag_parsed(tmp_path):
    p = tmp_path / "o.rnx"
    lines = [
        "     3.03           OBSERVATION DATA    M                   RINEX VERSION / TYPE",
        "G    2 C1C L1C".ljust(60) + "SYS / # / OBS TYPES",
        " " * 60 + "END OF HEADER",
        "> 2023 03 14 02 00  0.0000000  0  2",
        "G01" + f"{20000000.0:14.3f}  " + f"{105000000.0:14.3f}1 ",
        "G02" + f"{21000000.0:14.3f}  " + f"{110000000.0:14.3f}  ",
    ]
    p.write_text("\n".join(lines) + "\n")
    ep = rinex_obs.read_obs(str(p))[0]
    assert ep.sats["G01"].get("LLI1C") == 1.0 and "LLI1C" not in ep.sats["G02"]
