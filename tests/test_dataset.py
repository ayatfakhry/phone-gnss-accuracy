"""Checks on the real dataset. Skipped unless PHONEGNSS_DATA and PHONEGNSS_BRDC point at it."""
import math
import os

import pytest

DATA = os.environ.get("PHONEGNSS_DATA")
BRDC = os.environ.get("PHONEGNSS_BRDC")
pytestmark = pytest.mark.skipif(not (DATA and BRDC), reason="dataset not available")

SESSION = "2020-05-14-US-MTV-1"


@pytest.fixture(scope="module")
def setup(tmp_path_factory):
    import run_analysis as ra
    from phonegnss import rinex_obs

    nav = ra.NavSource(BRDC, os.environ.get("PHONEGNSS_IONO_NAV"), str(tmp_path_factory.mktemp("c")))
    epochs = rinex_obs.read_obs(os.path.join(DATA, SESSION, "Pixel4_GnssLog.20o"))
    return ra, nav, epochs


def test_observations(setup):
    _ra, _nav, epochs = setup
    assert len(epochs) > 1000 and len(epochs[0].sats) >= 4


def test_ephemerides(setup):
    from phonegnss import rinex_nav

    ra, nav, _ = setup
    ephs = nav.ephemerides(ra.doy_of(SESSION[:10]))
    eph = ephs[("G", "01")][0]
    xyz, dts = rinex_nav.sat_state(eph, eph.toe)
    assert 20_000e3 < math.sqrt(sum(c * c for c in xyz)) < 33_000e3 and abs(dts) < 1e-2


def test_solutions_in_the_bay_area(setup):
    from phonegnss import geodesy, spp

    ra, nav, epochs = setup
    doy = ra.doy_of(SESSION[:10])
    ephs, iono = nav.ephemerides(doy), nav.iono_for(doy)[0]
    a0 = (-2694000.0, -4297200.0, 3854300.0)
    n = 0
    for ep in epochs[:50]:
        obs = {s: {"pr": v[0], "cn0": v[2]} for s, v in ra.epoch_inputs(ep, "l1").items()}
        sol = spp.solve_epoch(ep.t, obs, ephs, iono, a0)
        if sol:
            lat, lon, _h = geodesy.ecef_to_lla(*sol["xyz"])
            assert 36.5 < lat < 38.5 and -123.0 < lon < -121.0
            a0, n = sol["xyz"], n + 1
    assert n > 45


def test_carrier_smoothing_engages(setup):
    from phonegnss.analysis import hatch_smooth

    ra, _nav, epochs = setup
    st = {}
    hatch_smooth([(ep.t, ra.epoch_inputs(ep, "l1")) for ep in epochs[:600]], stats=st)
    assert st["smoothed"] > st["reset"]
