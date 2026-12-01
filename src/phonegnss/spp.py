"""Single-point positioning: weighted least squares on code pseudoranges.

Estimates one receiver clock per constellation present in the epoch, which
absorbs the phone's inter-constellation hardware bias.
"""

import math

from . import geodesy, rinex_nav

C_LIGHT = 299792458.0
SYSTEMS = ("G", "E")


def _sat_geometry(t, sat_id, pr, eph_all, rx_xyz, clk_m=0.0):
    """Satellite position, clock and line of sight for one pseudorange.

    Transmit time in GPS time is t - pr/c - dts (the receiver clock cancels);
    the travel time used for the Earth-rotation correction is
    (pr - clk_m)/c + dts. Version 0.1 used pr/c for both, which ignores the
    satellite clock offset (up to about a millisecond) and moves the
    satellite by up to a few metres along its orbit.
    """
    ephs = eph_all.get((sat_id[0], sat_id[1:]))
    if not ephs:
        return None
    eph = rinex_nav.select_eph(ephs, t)
    if eph is None:
        return None
    t_sv = t - pr / C_LIGHT
    _xyz, dts = rinex_nav.sat_state(eph, t, t_tx=t_sv)
    if abs(dts) > 1e-2:
        # broadcast clock out of plausible range (corrupt nav record): drop
        return None
    xyz, dts = rinex_nav.sat_state(eph, t, t_tx=t_sv - dts)
    tau = (pr - clk_m) / C_LIGHT + dts
    xyz = rinex_nav.rotate_sagnac(xyz, tau)
    dx = xyz[0] - rx_xyz[0]
    dy = xyz[1] - rx_xyz[1]
    dz = xyz[2] - rx_xyz[2]
    rng = math.sqrt(dx * dx + dy * dy + dz * dz)
    if rng < 1e6:
        return None
    return xyz, dts, rng, (dx / rng, dy / rng, dz / rng)


def el_az(rx_xyz, sat_xyz):
    """Elevation and azimuth (degrees) of a satellite seen from rx_xyz."""
    lat, lon, _h = geodesy.ecef_to_lla(*rx_xyz)
    e, n, u = geodesy.ecef_to_enu(sat_xyz[0] - rx_xyz[0], sat_xyz[1] - rx_xyz[1],
                                  sat_xyz[2] - rx_xyz[2], lat, lon)
    dist = math.sqrt(e * e + n * n + u * u)
    el = math.degrees(math.asin(max(min(u / dist, 1.0), -1.0)))
    az = math.degrees(math.atan2(e, n)) % 360.0
    return el, az


def _atmos(el, az, lla, t, iono, use_tropo):
    """Modelled delay (m) to subtract from the pseudorange."""
    lat, lon, h = lla
    d = 0.0
    if use_tropo:
        d += geodesy.tropo_delay(el, h, lat)
    if iono:
        d += geodesy.klobuchar(iono["alpha"], iono["beta"], lat, lon, el, az, t)
    return d


def _rows(t, sats, eph_all, iono, rx, clocks, el_min, use_tropo, systems):
    lla = geodesy.ecef_to_lla(*rx)
    rows = []
    for sat, obs in sats.items():
        if sat[0] not in systems:
            continue
        geo = _sat_geometry(t, sat, obs["pr"], eph_all, rx, clocks.get(sat[0], 0.0))
        if geo is None:
            continue
        xyz, dts, rng, unit = geo
        el, az = el_az(rx, xyz)
        if el < el_min:
            continue
        y = obs["pr"] + C_LIGHT * dts - _atmos(el, az, lla, t, iono, use_tropo)
        cn0 = obs.get("cn0") or 40.0
        sigma = (0.3 + 0.9 / max(math.sin(math.radians(el)), 0.2)) * 10 ** (
            (40.0 - min(max(cn0, 20.0), 50.0)) / 20.0)
        rows.append((sat, unit, y - rng - clocks.get(sat[0], 0.0), sigma))
    return rows


def solve_epoch(t, sats, eph_all, iono, a0_xyz, el_min=10.0, use_tropo=True,
                reject_outliers=True, systems=SYSTEMS, max_iter=8):
    """Weighted least squares position from one epoch of pseudoranges.

    sats: {sat_id: {"pr": m, "cn0": dB-Hz}}.
    iono: {"alpha": [...], "beta": [...]} to apply the Klobuchar model, or None.
    systems: constellations to use; one clock unknown per constellation that
    has at least one satellite in the epoch.
    Returns {"xyz", "clocks", "nsat", "resid_rms", "used"} or None.
    """
    rx = list(a0_xyz)
    clocks = {}
    rows = []
    for _ in range(max_iter):
        rows = _rows(t, sats, eph_all, iono, rx, clocks, el_min, use_tropo, systems)
        present = [s for s in systems if any(r[0][0] == s for r in rows)]
        if len(rows) < 3 + len(present):
            return None
        delta = _wls(rows, present)
        if delta is None:
            return None
        for i in range(3):
            rx[i] += delta[i]
        for k, s in enumerate(present):
            clocks[s] = clocks.get(s, 0.0) + delta[3 + k]
        if max(abs(delta[0]), abs(delta[1]), abs(delta[2])) < 1e-4:
            break

    rows = _rows(t, sats, eph_all, iono, rx, clocks, el_min, use_tropo, systems)
    resid = {r[0]: r[2] for r in rows}
    rms = math.sqrt(sum(r * r for r in resid.values()) / len(resid))
    if reject_outliers and len(resid) > 3 + len({s[0] for s in resid}) + 1:
        # Detect and exclude: drop the largest residual, re-solve, and keep the
        # exclusion only if that satellite disagrees with the new solution by
        # more than max(12 m, 4 x the new residual RMS).
        worst = max(resid, key=lambda s: abs(resid[s]))
        keep = {s: o for s, o in sats.items() if s != worst}
        sol = solve_epoch(t, keep, eph_all, iono, rx, el_min, use_tropo,
                          reject_outliers=False, systems=systems, max_iter=max_iter)
        if sol is not None and sol["resid_rms"] is not None:
            check = _rows(t, {worst: sats[worst]}, eph_all, iono, list(sol["xyz"]),
                          sol["clocks"], el_min, use_tropo, systems)
            if check and abs(check[0][2]) > max(12.0, 4.0 * sol["resid_rms"]):
                sol = solve_epoch(t, keep, eph_all, iono, sol["xyz"], el_min, use_tropo,
                                  reject_outliers=True, systems=systems, max_iter=max_iter)
                if sol is not None:
                    sol["rejected"] = sorted(set(sol.get("rejected", [])) | {worst})
                    return sol

    return {"xyz": tuple(rx), "clocks": dict(clocks), "nsat": len(rows),
            "resid_rms": rms, "used": sorted(resid), "rejected": []}


def _wls(rows, present):
    """rows: (sat, unit, y, sigma). Unknowns: dx, dy, dz, one clock per present system."""
    n = 3 + len(present)
    ata = [[0.0] * n for _ in range(n)]
    atb = [0.0] * n
    for sat, unit, y, sigma in rows:
        w = 1.0 / sigma ** 2
        row = [-unit[0], -unit[1], -unit[2]] + [0.0] * len(present)
        row[3 + present.index(sat[0])] = 1.0
        for i in range(n):
            atb[i] += row[i] * y * w
            for j in range(n):
                ata[i][j] += row[i] * row[j] * w
    return _solve(ata, atb, n)


def _solve(a, b, n):
    m = [a[i][:] + [b[i]] for i in range(n)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) < 1e-12:
            return None
        m[col], m[piv] = m[piv], m[col]
        for r in range(n):
            if r == col:
                continue
            f = m[r][col] / m[col][col]
            for c in range(col, n + 1):
                m[r][c] -= f * m[col][c]
    return [m[i][n] / m[i][i] for i in range(n)]
