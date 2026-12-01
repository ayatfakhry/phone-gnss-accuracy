"""Solver: recovers a synthetic receiver from pseudoranges built with the same models."""
import math

import pytest

import synth
from phonegnss import geodesy, spp


@pytest.fixture(scope="module")
def world():
    ephs, iono = synth.constellation()
    return ephs, iono, geodesy.lla_to_ecef(*synth.RX_LLA), geodesy.lla_to_ecef(37.0, -122.5, 0.0)


def test_recovers_position_and_clocks(world):
    ephs, iono, rx, a0 = world
    obs = synth.pseudoranges(ephs, iono)
    sol = spp.solve_epoch(synth.T0, obs, ephs, iono, a0)
    assert math.dist(sol["xyz"], rx) < 0.02
    for sys, c in synth.CLOCK_M.items():
        assert sol["clocks"][sys] == pytest.approx(c, abs=0.05)


def test_ignoring_the_ionosphere_costs_metres(world):
    ephs, iono, rx, a0 = world
    obs = synth.pseudoranges(ephs, iono)
    sol = spp.solve_epoch(synth.T0, obs, ephs, None, a0)
    assert math.dist(sol["xyz"], rx) > 2.0


def test_gps_only_and_missing_constellation(world):
    """One clock per constellation present: an epoch without Galileo still solves (v0.1 did not)."""
    ephs, iono, rx, a0 = world
    obs = {s: o for s, o in synth.pseudoranges(ephs, iono).items() if s[0] == "G"}
    for systems in (("G",), ("G", "E")):
        sol = spp.solve_epoch(synth.T0, obs, ephs, iono, a0, systems=systems)
        assert sol is not None and math.dist(sol["xyz"], rx) < 0.05
        assert set(sol["clocks"]) == {"G"}


def test_outlier_rejected(world):
    ephs, iono, rx, a0 = world
    obs = synth.pseudoranges(ephs, iono)
    bad = sorted(obs)[0]
    obs[bad] = dict(obs[bad], pr=obs[bad]["pr"] + 80.0)
    sol = spp.solve_epoch(synth.T0, obs, ephs, iono, a0)
    assert bad not in sol["used"] and math.dist(sol["xyz"], rx) < 0.05


def test_too_few_satellites(world):
    ephs, iono, _rx, a0 = world
    obs = dict(list(synth.pseudoranges(ephs, iono).items())[:3])
    assert spp.solve_epoch(synth.T0, obs, ephs, iono, a0) is None


def test_elevation_azimuth(world):
    _e, _i, rx, _a = world
    lat, lon, h = synth.RX_LLA
    north = geodesy.lla_to_ecef(lat + 1.0, lon, h + 50000.0)
    el, az = spp.el_az(rx, north)
    assert az == pytest.approx(0.0, abs=0.5) or az == pytest.approx(360.0, abs=0.5)
    assert 0.0 < el < 90.0
