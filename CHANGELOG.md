# Changelog

## 0.2.0 - 2026-12-01

Code review of v0.1 before publication. The v0.1 results are kept unchanged
in `results/v0.1/`; the v0.2 run goes to `results/v0.2/`.

### Fixed
- A1: carrier phase is converted from cycles to metres before smoothing and
  combinations. In v0.1 the Hatch filter reset on every epoch, so the
  smoothed solution equalled the raw one, and the code-minus-carrier and
  ionosphere-free carrier values were meaningless.
- A2: GPS TGD is read from the third field of broadcast orbit 6, not from
  the SV-health field; unhealthy GPS satellites are dropped explicitly.
- A3: Galileo BGD is applied for E1 (E5a or E5b variant chosen from the
  data-source word); only the E1-B health bits exclude a satellite.
- A4: Klobuchar model rewritten (it referenced an undefined variable and
  mixed hours with seconds) and applied when coefficients are available,
  from the navigation file or from a separate GPS broadcast file
  (`--iono-nav`). Ionosphere headers are read in RINEX 2 and 3.
- A5: transmit time includes the satellite clock offset, and the
  Earth-rotation correction uses the geometric travel time.
- A6: one receiver clock per constellation present in the epoch, so epochs
  without Galileo satellites are solved.
- A7: README numbers corrected to match the result files: 17 drives and 39
  device-runs, 50,067 matched pairs in 32 comparable runs, availability
  92.9-100%, Galileo better in 8 of 11 runs, burst description.
- Saastamoinen model uses the receiver latitude; dead code removed.

### Added
- Hatch filter that estimates the code-minus-carrier step shared by all
  satellites in an epoch and resets on the RINEX loss-of-lock flag.
- Detect-and-exclude outlier handling with a leave-one-out check.
- GPS-only and no-ionosphere solutions for every run; per-run configuration
  and smoothing statistics in every result file.
- Command-line and environment configuration of data paths; gzipped
  navigation files read directly.
- Pre-registered checks for the v0.2 run (PREREGISTRATION.md), evaluated
  automatically by the dashboards.
- Static results page (`docs/index.html`) and Streamlit app, both built
  only from the result files.
- 66 tests that run without the dataset: RTKLIB reference values, CODE
  precise orbits and clocks, a real Pixel 6 RINEX file, a synthetic
  end-to-end session; plus dataset checks that run when the data is present.
- LICENSE, pyproject.toml, CI on Python 3.10-3.12.

### Removed
- `scripts/gps_only_check.py` (replaced by the per-run GPS-only solution),
  `scripts/make_dashboard.py` and `dashboard.html` (replaced by `dashboard/`).

## 0.1.0

First full run over the 17 drives.
