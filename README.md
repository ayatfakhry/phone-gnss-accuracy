# Smartphone GNSS accuracy against survey-grade truth

How far off is a phone's position, and what do you get by computing the
position yourself from the phone's raw satellite measurements? This project
measures both against a NovAtel SPAN reference on Google's Android raw GNSS
drives, with an independent positioning engine written from scratch in pure
Python.

**Results page:** https://ayatfakhry.github.io/phone-gnss-accuracy/
(built from `results/` by `dashboard/build.py`; an interactive version runs
with `streamlit run dashboard/app.py`).

**Status.** Two full runs are reported. Pipeline v0.1 produced the first
numbers; a line-by-line review of that code found defects in the raw
solution (listed below). Version 0.2 fixes them, each with a test, and the
outcome of the rerun was pre-registered in
[PREREGISTRATION.md](PREREGISTRATION.md) before it happened. Both sets of
numbers are below: v0.1 for comparison, v0.2 as the current result.

## Results of the v0.1 run

Horizontal position error against SPAN, root-mean-square per device-run,
median across runs (upper median, so every value is an actual run):

| environment | runs | phone's own fix (chipset) | raw L1 solution (this project) |
|---|---|---|---|
| open sky, Mountain View | 26 / 31 | 1.71 m | 5.09 m |
| urban, San Francisco | 6 / 6 | 1.86 m | 6.07 m |

The data cover 17 drives and 39 device-runs (Pixel 4, Pixel 4 XL, Pixel 4 XL
with a modified antenna, Xiaomi Mi 8). The run counts differ because some
chipset logs are missing or partial and one drive's reference could not be
time-aligned; those runs are left out rather than patched.

- **Same moments, both solutions.** Scoring both solutions only at the
  phone's fix times, against the reference at that instant: 50,067 matched
  pairs in 32 runs, median RMS 1.72 m for the phone's fix and 5.42 m for the
  raw solution (median 95th percentile 3.06 m and 9.57 m).
- **Where the raw solution wins.** On 2020-08-06-US-MTV-2 (Pixel 4) the
  phone's fix was more than 10 m off in 139 one-second samples between
  minutes 15 and 26, peaking at 129 m. Over the whole drive the raw
  solution's RMS was 5.20 m against 11.62 m for the phone.
- **Galileo.** On a subset of 4 drives (11 recordings) run with GPS only and
  with GPS and Galileo, the median RMS went from 6.99 m to 6.07 m, and
  Galileo helped in 8 of 11 recordings. All three exceptions are the phones
  on 2020-06-05-US-MTV-1.
- **Availability.** The raw solution produced a position in 92.9% to 100% of
  epochs per run.

The v0.1 carrier-smoothed and ionosphere-free results are not reported: the
review showed they were computed from carrier phase in the wrong unit (A1).

## Results of the v0.2 run

Version 0.2 reran all 17 drives (39 device-runs) with those defects fixed.
Horizontal error against SPAN, same convention as above:

| environment | runs | phone's own fix (chipset) | raw L1 solution (this project) |
|---|---|---|---|
| open sky, Mountain View | 26 / 31 | 1.71 m | 4.13 m |
| urban, San Francisco | 6 / 6 | 1.86 m | 4.66 m |

The raw solution improved from 5.09 m to 4.13 m open sky and from 6.07 m to
4.66 m urban. The phone's own fix is unchanged, as it should be: those
positions come from the receiver, not from this code.

- **Same moments, both solutions.** 50,109 matched pairs in 32 runs, median
  RMS 1.72 m for the phone's fix and 4.51 m for the raw solution (median
  95th percentile 3.06 m and 7.37 m). The gap between the two survives the
  code fixes.
- **Availability.** The raw solution produced a position in 93.1% to 100% of
  epochs per run.

### What was pre-registered, and how it came out

| id | check | outcome |
|---|---|---|
| P1 | The Klobuchar model helps | Pass: coefficients were found for every run, and the open-sky median fell from 4.20 m without the correction to 4.13 m with it |
| P2 | Carrier smoothing now works | Pass: on the median run 77% of L1 carrier observations are smoothed rather than reset, and open-sky smoothing gives 3.50 m against 4.13 m raw |
| P3 | The phone's own fix stays ahead | Pass: matched median 1.72 m against 4.51 m |
| P4 | Galileo helps overall | Pass: pooled median 4.19 m with GPS and Galileo against 6.49 m with GPS only, better in all 37 runs that produced a solution |
| P5 | The 2020-06-05 anomaly was a processing defect | Pass: GPS and Galileo beat GPS only on all three phones on 2020-06-05-US-MTV-1 |

The fixes do not make every number better, and the rest is reported as it is:

- Klobuchar helps at the open-sky median but not in every run. It came out
  0.004 m to 0.08 m worse in 14 of the 37 runs that produced a solution. At
  this latitude that is the size of the effect, and it is not smoothed over
  here.
- Two runs smooth less than half of their carrier observations: 21.6% on
  2020-05-14-US-MTV-2 (Pixel 4 XL, modified antenna) and 9.8% on
  2020-09-04-US-SF-1 (Pixel 4), where loss of lock resets the filter often.
- The ionosphere-free solution stays far worse than L1, 18.23 m open sky and
  25.23 m urban. With L1-only geometry and code noise it is a diagnostic,
  not a positioning result.
- The chipset comparison is missing for 5 device-runs whose chipset logs are
  not in the dataset, and for both phones on 2020-05-29-US-MTV-2, where the
  reference track could not be time-aligned. Those cells are left empty
  rather than filled.
- On 2020-08-06-US-MTV-2 (Pixel 4) the phone's fix was more than 10 m off in
  139 one-second samples between minutes 15 and 26, peaking at 129 m. Over
  that drive the raw solution's RMS was 5.30 m against 11.62 m for the
  phone's fix.

## What the code review found (fixed in v0.2)

| id | defect | consequence in v0.1 |
|---|---|---|
| A1 | Carrier phase used in cycles as if it were metres | The Hatch filter reset on every epoch, so "smoothed" equalled raw; the multipath proxy and the ionosphere-free carrier were meaningless |
| A2 | GPS TGD read from the SV-health column | Group delay never applied; unhealthy satellites dropped only by accident |
| A3 | Galileo group delay ignored, health word misused | E1 group delay never applied; any non-zero health bit, even for E5 signals, dropped the satellite |
| A4 | Klobuchar function broken and never called | No ionosphere correction. The merged BKG file has no coefficients, but the IGS GPS broadcast file of the same day does |
| A5 | Transmit time ignored the satellite clock | Satellites placed up to a millisecond off along their orbits |
| A6 | Epochs without Galileo could not be solved | Singular normal matrix, epoch dropped |
| A7 | README numbers that disagreed with the result files | Corrected above; `tests/test_results.py` now recomputes them |

The comparison between the phone's fix and the raw solution survives the
review; the raw solution is expected to improve once A2 to A5 are fixed.

### Other changes in v0.2

- Hatch filter that estimates the code-minus-carrier step shared by all
  satellites in an epoch (phones can step the receiver clock differently in
  code and carrier), and resets on the RINEX loss-of-lock flag.
- Outlier handling by detect-and-exclude with a leave-one-out check, instead
  of a single median-absolute-deviation pass that a large blunder could hide
  behind.
- GPS-only and no-ionosphere solutions for every run, so the Galileo and
  ionosphere comparisons cover all 39 recordings instead of a subset.
- Paths from the command line or environment instead of a hard-coded folder;
  per-run configuration recorded in every result file.

## Validation

The tests run without the dataset (`python -m pytest`):

- Klobuchar and Saastamoinen models reproduce RTKLIB's published unit-test
  values to 1e-8 m.
- Broadcast orbits agree with CODE rapid precise orbits to within 3 m, and
  broadcast GPS clocks with CODE precise clocks to within 3 ns.
- RINEX navigation record layout, health and group-delay columns, and
  ionosphere headers in RINEX 2 and 3.
- On a real Pixel 6 RINEX file, the carrier advances by the Doppler count in
  cycles; after conversion to metres it tracks the code.
- The solver recovers a synthetic receiver to a few millimetres; ignoring the
  ionosphere moves it by metres; GPS-only epochs and blunders are handled.
- A synthetic session folder (RINEX, broadcast file, SPAN and chipset NMEA)
  runs through the full driver and merge with known answers.
- Every README number and every dashboard value is recomputed from the
  result files; the dashboards contain no result numbers of their own.

## Data

[Android smartphones high accuracy GNSS datasets](https://www.kaggle.com/datasets/google/android-smartphones-high-accuracy-datasets),
released by Google under CC BY 4.0. Per drive and phone: RINEX 3 raw
measurements (GPS and Galileo, L1 and L5), the phone's own fix (NMEA) and
NovAtel SPAN 10 Hz reference positions.

> Fu, G. (Michael), Khider, M., van Diggelen, F., "Android Raw GNSS
> Measurement Datasets for Precise Positioning," ION GNSS+ 2020,
> pp. 1925-1937. https://doi.org/10.33012/2020.17628

No dataset files are redistributed. Broadcast navigation files:

- merged daily files `BRDC00WRD_S_2020DDD0000_01D_MN.rnx.gz` from the BKG
  IGS archive (igs.bkg.bund.de, folder `IGS/BRDC/2020/DDD/`);
- Klobuchar coefficients, which the merged files lack: the daily GPS
  broadcast navigation files, which carry the ION ALPHA and ION BETA header.
  NASA CDDIS holds them at
  `https://cddis.nasa.gov/archive/gnss/data/daily/2020/brdc/` behind a free
  Earthdata login, and files before December 2020 are Unix-compressed `.Z`.
  The v0.2 run used the same daily files from the SOPAC archive instead
  (`https://garner.ucsd.edu/pub/nav/2020/DDD/`, no login needed), one file
  per drive day, each checked to contain both ionosphere headers before use.

`tests/fixtures/` holds small public files used by the tests; their sources
and licences are listed in `tests/fixtures/README.md`.

## Method

- RINEX 3 observations, GPS and Galileo, L1/E1 code (`C1C`, falling back to
  other tracking modes), signal strength of at least 22 dB-Hz.
- Broadcast orbits and clocks at the transmit time (satellite clock
  included), relativistic correction, TGD / BGD for single-frequency users,
  health flags, Earth-rotation correction.
- Weighted least squares per epoch: signal-strength and elevation weights,
  10 degree mask, one receiver clock per constellation present (absorbs the
  phones' inter-system bias), Saastamoinen troposphere, Klobuchar
  ionosphere, detect-and-exclude outlier handling.
- Hatch carrier smoothing (100 s), L1+L5 ionosphere-free combination.
- Errors in east-north-up against the SPAN track, linearly interpolated;
  per-run and matched-timestamp statistics.

## Limits

- Broadcast orbits and clocks, single-frequency code in the main solution:
  no RTK, no ambiguity resolution, no sensor fusion. The raw-solution
  numbers describe exactly this setup.
- The phone's own fix is a black box; fixes with a quality flag of at least
  one are accepted.
- Six urban device-runs, all on one day, so the urban medians are thin.
- The Mi 8 chipset logs hold far fewer fixes than the Pixel logs, so its
  matched comparisons rest on fewer points.
- A corrupt broadcast-clock record in one daily file (GPS G23, day 249 of
  2020) is rejected by a plausibility guard on the satellite clock.

## Reproduce

```
pip install -e ".[test]"
python -m pytest                                  # no dataset needed

export PHONEGNSS_DATA=/path/to/train              # session folders 2020-..-US-...
export PHONEGNSS_BRDC=/path/to/brdc               # BRDC00WRD_S_2020DDD0000_01D_MN.rnx.gz
export PHONEGNSS_IONO_NAV='/path/to/gps/brdc{doy:03d}0.20n'
python scripts/run_analysis.py                    # -> results/v0.2/session_*.json
python scripts/merge.py results/v0.2              # -> results/v0.2/summary.json
python dashboard/build.py                         # -> docs/index.html
PHONEGNSS_DATA=... python -m pytest tests/test_dataset.py   # checks on the real data
```

The core package uses only the Python standard library; the dashboards need
`requirements-dashboard.txt`.

## Layout

- `src/phonegnss/` - geodesy and atmosphere models, RINEX readers, NMEA
  reader, signal definitions, solver, smoothing and statistics
- `scripts/` - analysis driver and merge
- `results/v0.1/` - per-session results and summary of the first run
- `dashboard/` - static page builder and Streamlit app
- `docs/` - the built results page
- `tests/` - unit, validation and end-to-end tests

## Licence

Code: MIT (see LICENSE). Dataset: Google, CC BY 4.0.
