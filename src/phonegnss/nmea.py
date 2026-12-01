"""NMEA GGA reader for the chipset fix and the SPAN reference."""


class Fix:
    __slots__ = ("t", "lat", "lon", "alt", "quality", "nsat")

    def __init__(self, t, lat, lon, alt, quality, nsat):
        self.t = t  # GPS seconds (UTC time in the file plus leap seconds)
        self.lat = lat
        self.lon = lon
        self.alt = alt
        self.quality = quality
        self.nsat = nsat


def _dm_to_deg(value, hemi):
    if not value:
        return None
    v = float(value)
    deg = int(v // 100)
    minutes = v - deg * 100
    out = deg + minutes / 60.0
    if hemi in ("S", "W"):
        out = -out
    return out


def read_gga(path, leap_seconds=18, date=None):
    """Read GGA sentences; times are converted from UTC to GPS seconds since 1980-01-06."""
    import datetime
    fixes = []
    with open(path, "r", errors="replace") as fh:
        for line in fh:
            if not line.startswith("$"):
                continue
            parts = line.strip().split(",")
            if parts[0][3:6] != "GGA":
                continue
            try:
                hh = int(parts[1][0:2])
                mi = int(parts[1][2:4])
                ss = float(parts[1][4:])
            except (ValueError, IndexError):
                continue
            lat = _dm_to_deg(parts[2], parts[3])
            lon = _dm_to_deg(parts[4], parts[5])
            if lat is None or lon is None:
                continue
            try:
                quality = int(parts[6])
                alt = float(parts[9])
            except (ValueError, IndexError):
                continue
            try:
                nsat = int(parts[7])
            except (ValueError, IndexError):
                nsat = 0
            if date is not None:
                y, mo, d = date
                base = datetime.datetime(y, mo, d)
            else:
                base = datetime.datetime(1980, 1, 6)
            ref = datetime.datetime(1980, 1, 6)
            t = (base - ref).total_seconds() + hh * 3600.0 + mi * 60.0 + ss + leap_seconds
            fixes.append(Fix(t, lat, lon, alt, quality, nsat))
    return fixes
