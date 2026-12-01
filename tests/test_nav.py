"""Broadcast navigation: record layout, health, group delay, ionosphere header, orbits and clocks."""
import math
import os

import pytest

import synth
from phonegnss import rinex_nav

FIX = os.path.join(os.path.dirname(__file__), "fixtures")
BRDM = os.path.join(FIX, "BRDM00DLR_S_20230730000_01D_MN.rnx")
BRDC = os.path.join(FIX, "BRDC00WRD_S_20230730000_01D_MN.rnx")


def _sp3(path):
    out, cur = {}, None
    for line in open(path):
        if line.startswith("*"):
            y, mo, d, h, mi, ss = line[2:].split()
            cur = rinex_nav.gps_seconds(int(y), int(mo), int(d), int(h), int(mi), float(ss))
        elif line.startswith("P") and cur is not None:
            x, y, z, c = (float(v) for v in line[4:60].split())
            out[(line[1:4], cur)] = ((x * 1e3, y * 1e3, z * 1e3), c * 1e-6)
    return out


def _clk(path):
    out = {}
    for line in open(path):
        if line.startswith("AS "):
            p = line.split()
            out[p[1]] = (rinex_nav.gps_seconds(*map(int, p[2:7]), float(p[7])), float(p[9]))
    return out


def test_orbit_6_columns(tmp_path):
    """TGD is the third field of broadcast orbit 6 and SV health the second (RINEX 3.04, A8).
    v0.1 read the second field as TGD."""
    ephs, iono = synth.constellation()
    eph = ephs[("G", "01")][0]
    eph.tgd, eph.health = -1.23e-8, 0
    path = tmp_path / "n.rnx"
    synth.write_nav(path, {("G", "01"): [eph]}, iono)
    got = rinex_nav.read_nav(str(path))[0][("G", "01")][0]
    assert got.tgd == pytest.approx(-1.23e-8) and got.health == 0
    _, dts = rinex_nav.sat_state(got, got.toc)
    _, dts0 = rinex_nav.sat_state(eph, eph.toc)
    assert dts == pytest.approx(dts0)


def test_unhealthy_satellites_dropped(tmp_path):
    ephs, iono = synth.constellation()
    g, e = ephs[("G", "01")][0], ephs[("E", "01")][0]
    g.health = 1
    e.health = 0b1000  # an E5a bit only: the E1 solution may still use it
    path = tmp_path / "n.rnx"
    synth.write_nav(path, {("G", "01"): [g], ("E", "01"): [e]}, iono)
    got, _ = rinex_nav.read_nav(str(path))
    assert ("G", "01") not in got and ("E", "01") in got
    assert ("G", "01") in rinex_nav.read_nav(str(path), keep_unhealthy=True)[0]


def test_real_file_group_delays_plausible():
    ephs, _ = rinex_nav.read_nav(BRDM)
    for lst in ephs.values():
        for e in lst:
            assert abs(e.tgd) < 5e-8 and e.health == 0


def test_galileo_bgd_follows_data_source():
    ephs, _ = rinex_nav.read_nav(BRDC)
    lines = open(BRDC).read().splitlines()
    i = next(k for k, ln in enumerate(lines) if ln.startswith("E01 "))
    src = int(float(lines[i + 5][23:42].replace("D", "E")))
    bgd_e5a = float(lines[i + 6][42:61].replace("D", "E"))
    bgd_e5b = float(lines[i + 6][61:80].replace("D", "E"))
    first = ephs[("E", "01")][0]
    assert first.tgd == (bgd_e5a if src & (1 << 8) else bgd_e5b)


def test_ionosphere_header_rinex2_rinex3_and_missing():
    r2 = rinex_nav.read_iono(os.path.join(FIX, "brdc1370.20n"))
    assert r2["alpha"] == pytest.approx([0.7451e-8, 0.2235e-7, -0.5960e-7, -0.1192e-6])
    assert r2["beta"] == pytest.approx([0.8602e5, 0.8192e5, -0.1311e6, -0.5243e6])
    r3 = rinex_nav.read_iono(BRDM)
    assert r3["alpha"] == pytest.approx([2.6077e-08, 7.4506e-09, -1.1921e-07, 0.0])
    assert r3["beta"] == pytest.approx([1.2902e05, 0.0, -2.6214e05, 1.3107e05])
    assert rinex_nav.read_iono(BRDC) is None  # BKG's merged file carries no Klobuchar lines


def test_broadcast_orbits_match_precise_orbits():
    """Broadcast positions against CODE rapid orbits: metre-level agreement expected."""
    ephs, _ = rinex_nav.read_nav(BRDM)
    sp3 = _sp3(os.path.join(FIX, "COD0OPSRAP_20230730000_01D_05M_ORB.SP3"))
    n = 0
    for (sat, t), (xyz, _c) in sp3.items():
        key = (sat[0], sat[1:])
        if key not in ephs:
            continue
        eph = rinex_nav.select_eph(ephs[key], t)
        b, _ = rinex_nav.sat_state(eph, t)
        assert math.dist(b, xyz) < 3.0, sat
        n += 1
    assert n >= 12


def test_broadcast_clocks_match_precise_clocks():
    """Clock polynomial against CODE rapid clocks: within a common datum offset per system."""
    ephs, _ = rinex_nav.read_nav(BRDM)
    clk = _clk(os.path.join(FIX, "COD0OPSRAP_20230730000_01D_30S_CLK.CLK"))
    diff = {}
    for sat, (t, c) in clk.items():
        key = (sat[0], sat[1:])
        if key in ephs:
            e = rinex_nav.select_eph(ephs[key], t)
            dt = t - e.toc
            diff[sat] = e.af0 + e.af1 * dt + e.af2 * dt * dt - c
    gps = [v for s, v in diff.items() if s[0] == "G"]
    gal = [v for s, v in diff.items() if s[0] == "E"]
    assert len(gps) == 2 and len(gal) == 2
    assert all(abs(v) < 3e-9 for v in gps)
    assert max(gps) - min(gps) < 1e-9 and max(gal) - min(gal) < 1e-9
