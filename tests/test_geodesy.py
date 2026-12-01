"""Coordinate frames and atmosphere models, checked against RTKLIB's published unit-test values."""
import datetime
import math

import pytest

from phonegnss import geodesy

# RTKLIB test/utest/t_atmos.c, utest1 (ionmodel): times are GPS time on 2007-01-16.
ION_A = [0.2e-7, -0.8e-8, -0.5e-7, 0.1e-6]
ION_B = [0.2e6, 0.2e6, -0.1e6, -0.1e7]
KLOBUCHAR_CASES = [
    (1, (35, 140), (60, 75), 6.73590532099438),
    (1, (-80, -170), (60, 75), 3.56895382197387),
    (1, (10, 30), (60, 75), 3.80716435655161),
    (13, (35, 140), (60, 75), 5.21796954585452),
    (22, (35, 140), (60, 75), 5.90190539264777),
    (1, (35, 140), (190, 3), 21.6345415123632),
    (1, (35, 140), (350, 60), 7.33844278822561),
    (1, (35, 140), (0, 90), 6.58339711400694),
]
# utest3 (tropmodel)
TROPO_CASES = [
    ((35, 100.0), 75, 0.5, 2.44799870144088),
    ((35, 100.0), 3, 0.5, 45.1808916506163),
    ((-80, 1000.0), 75, 0.5, 2.17295817298152),
    ((35, 100.0), -10, 0.0, 0.0),
    ((-80, 100000.0), 75, 0.0, 0.0),
    ((-80, -200.0), 75, 0.0, 0.0),
]


def _t(hour):
    return (datetime.datetime(2007, 1, 16, hour) - datetime.datetime(1980, 1, 6)).total_seconds()


@pytest.mark.parametrize("hour,pos,azel,expected", KLOBUCHAR_CASES)
def test_klobuchar_matches_rtklib(hour, pos, azel, expected):
    got = geodesy.klobuchar(ION_A, ION_B, pos[0], pos[1], azel[1], azel[0], _t(hour))
    assert got == pytest.approx(expected, abs=1e-8)


def test_klobuchar_below_horizon_is_zero():
    assert geodesy.klobuchar(ION_A, ION_B, 35, 140, -1.0, 0.0, _t(1)) == 0.0


@pytest.mark.parametrize("pos,el,humidity,expected", TROPO_CASES)
def test_saastamoinen_matches_rtklib(pos, el, humidity, expected):
    assert geodesy.saastamoinen(pos[0], pos[1], el, humidity) == pytest.approx(expected, abs=1e-8)


def test_tropo_delay_floors_elevation():
    assert geodesy.tropo_delay(1.0, 30.0, 37.4) == geodesy.saastamoinen(37.4, 30.0, 5.0)


def test_ecef_lla_roundtrip():
    for lat, lon, h in ((37.422, -122.084, 12.0), (-33.9, 151.2, 2500.0), (89.9, 10.0, -20.0)):
        x, y, z = geodesy.lla_to_ecef(lat, lon, h)
        la, lo, hh = geodesy.ecef_to_lla(x, y, z)
        assert la == pytest.approx(lat, abs=1e-9) and lo == pytest.approx(lon, abs=1e-9)
        assert hh == pytest.approx(h, abs=1e-4)


def test_enu_axes():
    lat, lon = 37.4, -122.1
    up = geodesy.enu_rotation(lat, lon)[2]
    x, y, z = geodesy.lla_to_ecef(lat, lon, 0.0)
    x2, y2, z2 = geodesy.lla_to_ecef(lat, lon, 100.0)
    e, n, u = geodesy.ecef_to_enu(x2 - x, y2 - y, z2 - z, lat, lon)
    assert abs(e) < 1e-6 and abs(n) < 1e-6 and u == pytest.approx(100.0, abs=1e-6)
    assert math.isclose(sum(c * c for c in up), 1.0)
