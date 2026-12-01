"""Broadcast navigation: RINEX 3 GPS/Galileo ephemerides, satellite state, ionosphere header.

Record layout (RINEX 3.04, appendix A8/A10): after the epoch line there are
seven "broadcast orbit" lines of four 19-character fields starting at column 4.

    orbit 6, GPS:     SV accuracy, SV health, TGD, IODC
    orbit 6, Galileo: SISA, SV health, BGD E5a/E1, BGD E5b/E1

Version 0.1 read the second field of orbit 6 (SV health) as TGD, so the GPS
group delay was never applied and unhealthy satellites were only dropped by
accident. Both are now handled explicitly.
"""

import datetime
import math

MU_GPS = 3.986005e14
MU_GAL = 3.986004418e14
OMEGA_E = 7.2921151467e-5
C_LIGHT = 299792458.0
F_REL = -4.442807633e-10
GPS_WEEK = 604800.0
_EPOCH = datetime.datetime(1980, 1, 6)


class Ephemeris:
    __slots__ = (
        "sat", "sys", "toc", "af0", "af1", "af2", "iode", "crs", "dn", "m0",
        "cuc", "e", "cus", "sqrt_a", "toe", "cic", "omega0", "cis", "i0",
        "crc", "omega", "omega_dot", "idot", "week", "tgd", "health",
    )


def _f(txt):
    txt = txt.strip()
    if not txt:
        return 0.0
    return float(txt.replace("D", "E").replace("d", "e"))


def _field(line, k):
    """k-th 19-character field of a broadcast-orbit line (k = 0..3)."""
    return _f(line[4 + 19 * k:4 + 19 * (k + 1)])


def gps_seconds(y, mo, d, hh=0, mi=0, ss=0.0):
    """Seconds since the GPS epoch 1980-01-06 for a calendar date in GPS time."""
    whole = int(ss)
    micro = int(round((ss - whole) * 1e6))
    dt = datetime.datetime(y, mo, d, hh, mi, whole) + datetime.timedelta(microseconds=micro)
    return (dt - _EPOCH).total_seconds()


def read_iono(path):
    """GPS Klobuchar coefficients from a RINEX 2 or 3 navigation header.

    Returns {"alpha": [4 floats], "beta": [4 floats]} or None when the header
    does not carry them (BKG's merged BRDC00WRD files, for example, do not).
    """
    alpha = beta = None
    with open(path, "r", errors="replace") as fh:
        for line in fh:
            label = line[60:].rstrip("\n").strip()
            if label.startswith("END OF HEADER"):
                break
            if label.startswith("ION ALPHA"):  # RINEX 2: 2X,4D12.4
                alpha = [_f(line[2 + 12 * k:2 + 12 * (k + 1)]) for k in range(4)]
            elif label.startswith("ION BETA"):
                beta = [_f(line[2 + 12 * k:2 + 12 * (k + 1)]) for k in range(4)]
            elif label.startswith("IONOSPHERIC CORR"):  # RINEX 3: A4,1X,4D12.4
                key = line[0:4].strip()
                vals = [_f(line[5 + 12 * k:5 + 12 * (k + 1)]) for k in range(4)]
                if key == "GPSA":
                    alpha = vals
                elif key == "GPSB":
                    beta = vals
    if alpha is None or beta is None:
        return None
    if not any(alpha) and not any(beta):
        return None
    return {"alpha": alpha, "beta": beta}


def read_nav(path, systems=("G", "E"), keep_unhealthy=False):
    """Parse a RINEX 3 navigation file.

    Returns ({(sys, prn): [Ephemeris]}, iono) where iono is the dict from
    read_iono or None.
    """
    out = {}
    with open(path, "r", errors="replace") as fh:
        lines = fh.readlines()
    i = 0
    while i < len(lines):
        if "END OF HEADER" in lines[i][60:]:
            i += 1
            break
        i += 1
    while i < len(lines):
        line = lines[i]
        sys = line[0]
        if sys not in systems or len(line) < 60 or line[1:3].strip() == "":
            i += 1
            continue
        prn = line[1:3]
        try:
            toc = gps_seconds(int(line[4:8]), int(line[9:11]), int(line[12:14]),
                              int(line[15:17]), int(line[18:20]), float(line[21:23]))
            af0 = _f(line[23:42])
            af1 = _f(line[42:61])
            af2 = _f(line[61:80])
            o = lines[i + 1:i + 8]
            if len(o) < 7:
                break
            eph = Ephemeris()
            eph.sys, eph.sat = sys, sys + prn
            eph.toc, eph.af0, eph.af1, eph.af2 = toc, af0, af1, af2
            eph.iode, eph.crs, eph.dn, eph.m0 = (_field(o[0], k) for k in range(4))
            eph.cuc, eph.e, eph.cus, eph.sqrt_a = (_field(o[1], k) for k in range(4))
            toe_sow, eph.cic, eph.omega0, eph.cis = (_field(o[2], k) for k in range(4))
            eph.i0, eph.crc, eph.omega, eph.omega_dot = (_field(o[3], k) for k in range(4))
            eph.idot = _field(o[4], 0)
            eph.week = _field(o[4], 2)  # Galileo week is aligned with GPS week in RINEX 3
            eph.health = int(_field(o[5], 1))
            if sys == "G":
                eph.tgd = _field(o[5], 2)
            else:
                # Galileo data-source word: bit 8 = clock for E5a,E1 (F/NAV),
                # bit 9 = clock for E5b,E1 (I/NAV). An E1-only user applies the
                # matching BGD (Galileo OS SIS ICD, section 5.1.5).
                src = int(_field(o[4], 1))
                eph.tgd = _field(o[5], 2) if src & (1 << 8) else _field(o[5], 3)
        except (ValueError, IndexError):
            i += 1
            continue
        eph.toe = eph.week * GPS_WEEK + toe_sow
        i += 8
        if not (1000.0 < eph.sqrt_a < 10000.0) or not (0.0 <= eph.e < 0.3):
            continue
        if not keep_unhealthy and not healthy(eph):
            continue
        out.setdefault((sys, prn), []).append(eph)
    return out, read_iono(path)


def healthy(eph):
    """GPS: all health bits zero. Galileo: E1-B signal-health and data-validity bits zero."""
    if eph.sys == "G":
        return eph.health == 0
    # Galileo SV health word: bit0 E1B DVS, bits1-2 E1B HS (plus E5a/E5b bits above)
    return (eph.health & 0b111) == 0


def select_eph(eph_list, t_gps):
    """Ephemeris whose time of ephemeris is closest to the epoch (within 4 h)."""
    best = None
    best_dt = None
    for eph in eph_list:
        dt = t_gps - eph.toe
        if abs(dt) > 4 * 3600.0:
            continue
        if best_dt is None or abs(dt) < abs(best_dt):
            best, best_dt = eph, dt
    return best


def sat_state(eph, t_gps, t_tx=None):
    """Satellite ECEF position (m, at transmit time) and clock bias (s).

    The clock bias includes the relativistic term and the group delay for the
    single-frequency signal (GPS L1 C/A: TGD, Galileo E1: BGD E5b/E1).
    """
    t = t_gps if t_tx is None else t_tx
    mu = MU_GPS if eph.sys == "G" else MU_GAL
    tk = t - eph.toe
    a = eph.sqrt_a ** 2
    n = math.sqrt(mu / a ** 3) + eph.dn
    mk = eph.m0 + n * tk
    ek = mk
    for _ in range(30):
        ek_new = mk + eph.e * math.sin(ek)
        if abs(ek_new - ek) < 1e-14:
            ek = ek_new
            break
        ek = ek_new
    sin_e, cos_e = math.sin(ek), math.cos(ek)
    vk = math.atan2(math.sqrt(1.0 - eph.e ** 2) * sin_e, cos_e - eph.e)
    phik = vk + eph.omega
    s2, c2 = math.sin(2 * phik), math.cos(2 * phik)
    u = phik + eph.cus * s2 + eph.cuc * c2
    r = a * (1.0 - eph.e * cos_e) + eph.crs * s2 + eph.crc * c2
    inc = eph.i0 + eph.cis * s2 + eph.cic * c2 + eph.idot * tk
    xp, yp = r * math.cos(u), r * math.sin(u)
    toe_sow = eph.toe - eph.week * GPS_WEEK
    omega = eph.omega0 + (eph.omega_dot - OMEGA_E) * tk - OMEGA_E * toe_sow
    x = xp * math.cos(omega) - yp * math.cos(inc) * math.sin(omega)
    y = xp * math.sin(omega) + yp * math.cos(inc) * math.cos(omega)
    z = yp * math.sin(inc)
    dt_clock = t - eph.toc
    dts = eph.af0 + eph.af1 * dt_clock + eph.af2 * dt_clock ** 2
    dts += F_REL * eph.e * eph.sqrt_a * sin_e
    dts -= eph.tgd
    return (x, y, z), dts


def rotate_sagnac(xyz, tau):
    """Earth rotation during signal travel time."""
    th = OMEGA_E * tau
    c, s = math.cos(th), math.sin(th)
    x, y, z = xyz
    return (c * x + s * y, -s * x + c * y, z)
