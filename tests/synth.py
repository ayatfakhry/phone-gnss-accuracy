"""Synthetic constellation and pseudoranges for solver tests (no dataset needed)."""
import copy
import math
import os

from phonegnss import geodesy, rinex_nav, spp

FIX = os.path.join(os.path.dirname(__file__), "fixtures")
NAV = os.path.join(FIX, "BRDM00DLR_S_20230730000_01D_MN.rnx")
T0 = rinex_nav.gps_seconds(2023, 3, 14, 2, 0, 0)
RX_LLA = (37.4220, -122.0841, 30.0)  # Mountain View
CLOCK_M = {"G": 1234.5, "E": 1034.5}  # receiver clock per system, metres


def constellation():
    """Real GPS/Galileo ephemerides, cloned into 6 planes x 4 slots per system."""
    ephs, iono = rinex_nav.read_nav(NAV)
    out = {}
    for sys, base_prn in (("G", "01"), ("E", "01")):
        base = rinex_nav.select_eph(ephs[(sys, base_prn)], T0)
        k = 0
        for plane in range(6):
            for slot in range(4):
                e = copy.copy(base)
                e.omega0 = base.omega0 + plane * math.pi / 3.0
                e.m0 = base.m0 + slot * math.pi / 2.0 + plane * 0.3
                k += 1
                prn = f"{k:02d}"
                e.sat = sys + prn
                out[(sys, prn)] = [e]
    return out, iono


def pseudoranges(ephs, iono, t=T0, rx_lla=RX_LLA, el_min=12.0, noise=None):
    rx = geodesy.lla_to_ecef(*rx_lla)
    obs = {}
    for (sys, prn), lst in ephs.items():
        eph = lst[0]
        tau = 0.075
        for _ in range(6):  # light-time iteration in GPS time
            xyz, dts = rinex_nav.sat_state(eph, t, t_tx=t - tau)
            xyz = rinex_nav.rotate_sagnac(xyz, tau)
            rng = math.dist(xyz, rx)
            tau = rng / spp.C_LIGHT
        el, az = spp.el_az(rx, xyz)
        if el < el_min:
            continue
        pr = (rng + CLOCK_M[sys] - spp.C_LIGHT * dts
              + geodesy.tropo_delay(el, rx_lla[2], rx_lla[0]))
        if iono:
            pr += geodesy.klobuchar(iono["alpha"], iono["beta"], rx_lla[0], rx_lla[1], el, az, t)
        if noise:
            pr += noise(sys + prn)
        obs[sys + prn] = {"pr": pr, "cn0": 40.0}
    return obs


# ---------------------------------------------------------------- files
def _d(v):
    return f"{v: .12e}".replace("e", "E").rjust(19)


def write_nav(path, ephs, iono):
    """Write ephemerides as a RINEX 3.04 navigation file (enough for read_nav)."""
    lines = ["     3.04           N: GNSS NAV DATA    M: MIXED            RINEX VERSION / TYPE\n"]
    if iono:
        for key, vals in (("GPSA", iono["alpha"]), ("GPSB", iono["beta"])):
            body = key + " " + "".join(f"{v:12.4E}" for v in vals)
            lines.append(body.ljust(60) + "IONOSPHERIC CORR\n")
    lines.append(" " * 60 + "END OF HEADER\n")
    for (sys, prn), lst in sorted(ephs.items()):
        for e in lst:
            import datetime
            toc = datetime.datetime(1980, 1, 6) + datetime.timedelta(seconds=e.toc)
            head = f"{sys}{prn} {toc:%Y %m %d %H %M %S}"
            lines.append(head + _d(e.af0) + _d(e.af1) + _d(e.af2) + "\n")
            toe_sow = e.toe - e.week * rinex_nav.GPS_WEEK
            src = 517.0 if sys == "E" else 0.0  # Galileo: I/NAV, clock for E5b,E1
            orbit = [
                (e.iode, e.crs, e.dn, e.m0), (e.cuc, e.e, e.cus, e.sqrt_a),
                (toe_sow, e.cic, e.omega0, e.cis), (e.i0, e.crc, e.omega, e.omega_dot),
                (e.idot, src, e.week, 0.0),
                (2.0, float(e.health), e.tgd if sys == "G" else 0.0, e.tgd if sys == "E" else 0.0),
                (0.0, 0.0, 0.0, 0.0),
            ]
            for row in orbit:
                lines.append("    " + "".join(_d(v) for v in row) + "\n")
    with open(path, "w") as fh:
        fh.writelines(lines)


def _gga(t_gps, lla, quality=1):
    import datetime
    utc = datetime.datetime(1980, 1, 6) + datetime.timedelta(seconds=t_gps - 18)
    lat, lon, h = lla

    def dm(v, w):
        a = abs(v)
        d = int(a)
        return f"{d:0{w}d}{(a - d) * 60:09.6f}"

    return (f"$GPGGA,{utc:%H%M%S}.{utc.microsecond // 10000:02d},{dm(lat, 2)},{'N' if lat >= 0 else 'S'},"
            f"{dm(lon, 3)},{'E' if lon >= 0 else 'W'},{quality},12,0.8,{h:.3f},M,0.0,M,,*00\n")


def _rmc(t_gps):
    import datetime
    utc = datetime.datetime(1980, 1, 6) + datetime.timedelta(seconds=t_gps - 18)
    return f"$GPRMC,{utc:%H%M%S}.00,A,,,,,0.0,0.0,{utc:%d%m%y},,,A*00\n"


def make_session(root, name="2023-03-14-US-MTV-1", device="Pixel4", n=120, code_noise=0.8,
                 seed=7, chipset_offset_m=1.5):
    """A complete synthetic session folder plus nav file; returns (session_dir, brdc_dir, truth)."""
    import random

    rng = random.Random(seed)
    ephs, iono = constellation()
    brdc = os.path.join(root, "brdc")
    sdir = os.path.join(root, "train", name)
    os.makedirs(brdc, exist_ok=True)
    os.makedirs(sdir, exist_ok=True)
    write_nav(os.path.join(brdc, "SYNT00XXX_S_20230730000_01D_MN.rnx"), ephs, iono)

    lat0, lon0, h0 = RX_LLA
    m_per_deg_lon = 111320.0 * math.cos(math.radians(lat0))

    def truth_at(t):  # driving east at 10 m/s
        return (lat0, lon0 + 10.0 * (t - T0) / m_per_deg_lon, h0)

    g = (1575.42 / 1176.45) ** 2
    lam1 = spp.C_LIGHT / 1575.42e6
    lam5 = spp.C_LIGHT / 1176.45e6
    amb = {}
    obs_lines = []
    for k in range(n):
        t = T0 + k
        lla = truth_at(t)
        rx = geodesy.lla_to_ecef(*lla)
        epoch = []
        for (sys, prn), lst in sorted(ephs.items()):
            eph = lst[0]
            tau = 0.075
            for _ in range(6):
                xyz, dts = rinex_nav.sat_state(eph, t, t_tx=t - tau)
                xyz = rinex_nav.rotate_sagnac(xyz, tau)
                rho = math.dist(xyz, rx)
                tau = rho / spp.C_LIGHT
            el, az = spp.el_az(rx, xyz)
            if el < 12.0:
                continue
            trop = geodesy.tropo_delay(el, lla[2], lla[0])
            ion = geodesy.klobuchar(iono["alpha"], iono["beta"], lla[0], lla[1], el, az, t)
            drift = 40.0 * k  # receiver clock ramp seen in the code but not in the carrier
            base = rho + CLOCK_M[sys] - spp.C_LIGHT * dts + trop
            pr1 = base + ion + drift + rng.gauss(0.0, code_noise)
            pr5 = base + g * ion + drift + rng.gauss(0.0, code_noise)
            amb.setdefault(sys + prn, rng.uniform(-1e5, 1e5))
            car1 = (base - ion + amb[sys + prn] + rng.gauss(0.0, 0.003)) / lam1
            car5 = (base - g * ion + amb[sys + prn] + rng.gauss(0.0, 0.003)) / lam5
            epoch.append((sys + prn, pr1, car1, 42.0, pr5, car5, 38.0))
        obs_lines.append((t, epoch))

    types = ["C1C", "L1C", "D1C", "S1C", "C5X", "L5X", "D5X", "S5X"]
    with open(os.path.join(sdir, f"{device}_GnssLog.20o"), "w") as fh:
        fh.write("     3.03           OBSERVATION DATA    M                   RINEX VERSION / TYPE\n")
        for sys in ("G", "E"):
            fh.write((f"{sys}    {len(types)} " + " ".join(types)).ljust(60) + "SYS / # / OBS TYPES\n")
        fh.write(" " * 60 + "END OF HEADER\n")
        import datetime
        for t, epoch in obs_lines:
            dt = datetime.datetime(1980, 1, 6) + datetime.timedelta(seconds=t)
            fh.write(f"> {dt:%Y %m %d %H %M} {dt.second:10.7f}  0{len(epoch):3d}\n")
            for sat, pr1, car1, s1, pr5, car5, s5 in epoch:
                vals = [pr1, car1, 0.0, s1, pr5, car5, 0.0, s5]
                fh.write(sat + "".join(f"{v:14.3f}  " for v in vals).rstrip() + "\n")

    with open(os.path.join(sdir, f"SPAN_{device}_10Hz.nmea"), "w") as fh:
        fh.write(_rmc(T0 - 5))
        for k in range(-50, n * 10 + 50):
            t = T0 + k / 10.0
            fh.write(_gga(t, truth_at(t), quality=4))
    with open(os.path.join(sdir, f"{device}_chipset.nmea"), "w") as fh:
        fh.write(_rmc(T0))
        for k in range(n):
            t = T0 + k
            lat, lon, h = truth_at(t)
            fh.write(_gga(t, (lat + chipset_offset_m / 111000.0, lon, h)))
    return sdir, brdc
