"""WGS84 conversions, local ENU frame, Saastamoinen troposphere, Klobuchar ionosphere.

The troposphere and ionosphere models follow the formulas used by RTKLIB
(tropmodel, ionmodel), which implement Saastamoinen (1972) and IS-GPS-200
section 20.3.3.5.2.5. The unit tests check both against RTKLIB's own
published test values.
"""

import math

WGS84_A = 6378137.0
WGS84_F = 1.0 / 298.257223563
WGS84_E2 = WGS84_F * (2.0 - WGS84_F)
C_LIGHT = 299792458.0


def lla_to_ecef(lat_deg, lon_deg, h):
    lat = math.radians(lat_deg)
    lon = math.radians(lon_deg)
    sl = math.sin(lat)
    cl = math.cos(lat)
    n = WGS84_A / math.sqrt(1.0 - WGS84_E2 * sl * sl)
    x = (n + h) * cl * math.cos(lon)
    y = (n + h) * cl * math.sin(lon)
    z = (n * (1.0 - WGS84_E2) + h) * sl
    return x, y, z


def ecef_to_lla(x, y, z):
    lon = math.atan2(y, x)
    p = math.hypot(x, y)
    lat = math.atan2(z, p * (1.0 - WGS84_E2))
    h = 0.0
    for _ in range(8):
        sl = math.sin(lat)
        n = WGS84_A / math.sqrt(1.0 - WGS84_E2 * sl * sl)
        h = p / math.cos(lat) - n
        lat = math.atan2(z, p * (1.0 - WGS84_E2 * n / (n + h)))
    return math.degrees(lat), math.degrees(lon), h


def enu_rotation(lat_deg, lon_deg):
    """Rows are the east, north and up unit vectors in ECEF."""
    lat = math.radians(lat_deg)
    lon = math.radians(lon_deg)
    sl, cl = math.sin(lat), math.cos(lat)
    so, co = math.sin(lon), math.cos(lon)
    return (
        (-so, co, 0.0),
        (-sl * co, -sl * so, cl),
        (cl * co, cl * so, sl),
    )


def ecef_to_enu(dx, dy, dz, lat_deg, lon_deg):
    rot = enu_rotation(lat_deg, lon_deg)
    e = rot[0][0] * dx + rot[0][1] * dy + rot[0][2] * dz
    n = rot[1][0] * dx + rot[1][1] * dy + rot[1][2] * dz
    u = rot[2][0] * dx + rot[2][1] * dy + rot[2][2] * dz
    return e, n, u


def saastamoinen(lat_deg, h_m, el_deg, humidity=0.5):
    """Slant tropospheric delay (m), Saastamoinen with a standard atmosphere.

    Returns 0 outside the model's validity (height below -100 m or above
    10 km, satellite at or below the horizon).
    """
    if h_m < -100.0 or h_m > 1.0e4 or el_deg <= 0.0:
        return 0.0
    hgt = max(h_m, 0.0)
    pres = 1013.25 * (1.0 - 2.2557e-5 * hgt) ** 5.2568
    temp = 15.0 - 6.5e-3 * hgt + 273.16
    e = 6.108 * humidity * math.exp((17.15 * temp - 4684.0) / (temp - 38.45))
    cos_z = math.cos(math.pi / 2.0 - math.radians(el_deg))
    lat = math.radians(lat_deg)
    hydro = 0.0022768 * pres / (1.0 - 0.00266 * math.cos(2.0 * lat) - 0.00028 * hgt / 1e3) / cos_z
    wet = 0.002277 * (1255.0 / temp + 0.05) * e / cos_z
    return hydro + wet


def tropo_delay(el_deg, h_m, lat_deg=0.0, humidity=0.5):
    """Saastamoinen slant delay used by the solver (elevation floored at 5 deg)."""
    return saastamoinen(lat_deg, h_m, max(el_deg, 5.0), humidity)


def klobuchar(alpha, beta, lat_deg, lon_deg, el_deg, az_deg, t_gps):
    """Broadcast (Klobuchar) ionospheric delay at L1 in metres.

    alpha, beta: the eight broadcast coefficients (GPSA / GPSB header lines).
    t_gps: GPS time in seconds; only the time of day matters.
    """
    if el_deg <= 0.0:
        return 0.0
    el_sc = el_deg / 180.0  # semicircles
    az = math.radians(az_deg)
    psi = 0.0137 / (el_sc + 0.11) - 0.022
    phi = lat_deg / 180.0 + psi * math.cos(az)
    phi = max(min(phi, 0.416), -0.416)
    lam = lon_deg / 180.0 + psi * math.sin(az) / math.cos(phi * math.pi)
    phi += 0.064 * math.cos((lam - 1.617) * math.pi)  # geomagnetic latitude
    tt = 43200.0 * lam + t_gps
    tt -= math.floor(tt / 86400.0) * 86400.0
    f = 1.0 + 16.0 * (0.53 - el_sc) ** 3
    amp = alpha[0] + phi * (alpha[1] + phi * (alpha[2] + phi * alpha[3]))
    per = beta[0] + phi * (beta[1] + phi * (beta[2] + phi * beta[3]))
    amp = max(amp, 0.0)
    per = max(per, 72000.0)
    x = 2.0 * math.pi * (tt - 50400.0) / per
    if abs(x) < 1.57:
        delay = 5e-9 + amp * (1.0 + x * x * (-0.5 + x * x / 24.0))
    else:
        delay = 5e-9
    return C_LIGHT * f * delay
