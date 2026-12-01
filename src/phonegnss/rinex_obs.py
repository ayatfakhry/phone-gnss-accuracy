"""Minimal RINEX 3 observation reader for the phone recordings.

Only what the analysis needs: epoch time, satellite id and the pseudorange,
carrier, Doppler and signal strength of each observation code present.

Units are as stored in RINEX: pseudorange in metres, carrier phase in
cycles, Doppler in Hz, signal strength in dB-Hz. Use phonegnss.signals to
convert carrier phase to metres before combining it with pseudorange.
"""

from .rinex_nav import gps_seconds


class Epoch:
    __slots__ = ("t", "sats")

    def __init__(self, t):
        self.t = t  # GPS seconds since 1980-01-06 (float)
        self.sats = {}  # sat id -> {code: value}


def _parse_obs_types(line):
    sys = line[0]
    types = line[7:60].split()
    return sys, types


def read_obs(path):
    """Yield Epoch objects. Values are floats; blank fields are omitted."""
    epochs = []
    obs_types = {}
    with open(path, "r", errors="replace") as fh:
        for line in fh:
            label = line[60:].rstrip("\n")
            if "END OF HEADER" in label:
                break
            if label.startswith("SYS / # / OBS TYPES"):
                sys, types = _parse_obs_types(line)
                if sys.strip():
                    obs_types.setdefault(sys, [])
                if types:
                    obs_types[sys].extend(types)
        cur = None
        for line in fh:
            if not line.strip():
                continue
            if line.startswith(">"):
                y = int(line[2:6])
                mo = int(line[7:9])
                d = int(line[10:12])
                hh = int(line[13:15])
                mi = int(line[16:18])
                ss = float(line[19:31])
                flag = int(line[31:33]) if line[31:33].strip() else 0
                t = gps_seconds(y, mo, d, hh, mi, ss)
                if flag > 1:  # event flags other than "ok"
                    cur = None
                    continue
                cur = Epoch(t)
                epochs.append(cur)
                continue
            if cur is None:
                continue
            sys = line[0]
            types = obs_types.get(sys)
            if not types:
                continue
            sat = line[0:3].strip()
            vals = {}
            for i, code in enumerate(types):
                field = line[3 + 16 * i:3 + 16 * (i + 1)]
                if len(field) < 14:
                    break
                txt = field[:14].strip()
                if txt:
                    try:
                        vals[code] = float(txt)
                    except ValueError:
                        continue
                    lli = field[14:15]
                    if code[0] == "L" and lli.isdigit() and int(lli) & 1:
                        vals["LLI" + code[1:]] = 1.0  # loss of lock since previous epoch
            if vals:
                cur.sats[sat] = vals
    return epochs
