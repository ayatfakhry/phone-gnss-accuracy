# Pre-registered checks for the v0.2 run

Written on 2026-12-01, before any v0.2 result existed. The v0.2 pipeline
fixes defects found in a code review (see CHANGELOG.md). The checks below
say in advance what the rerun is expected to show, so that the outcome is
reported whatever it is. The dashboard evaluates them automatically from
`results/v0.2/summary.json`; until that file exists they show as pending.

All medians are upper medians of per-run horizontal RMS values (metres),
as everywhere else in this project. "Open sky" means the Mountain View
drives.

| id | check | passes when |
|---|---|---|
| P1 | The Klobuchar model helps | Klobuchar coefficients were found for every run, and the open-sky median of `spp_l1` is lower than the open-sky median of `spp_l1_noiono` |
| P2 | Carrier smoothing now works | On the median run at least half of the L1 carrier observations are smoothed rather than reset, and the open-sky median of `smoothed` is not higher than that of `spp_l1` |
| P3 | The phone's own fix stays ahead | In the matched-timestamp comparison the median chipset RMS is lower than the median `spp_l1` RMS |
| P4 | Galileo helps overall | Across all runs, the median of `spp_l1` (GPS + Galileo) is not higher than the median of `spp_l1_gps` (GPS only) |
| P5 | The 2020-06-05 Galileo anomaly was a processing defect | On 2020-06-05-US-MTV-1, GPS + Galileo is not worse than GPS only on at least two of the three phones |

P1 to P3 are expected to pass. P4 and P5 are open questions: in v0.1,
Galileo made all three phones on 2020-06-05 worse, and v0.1 neither applied
Galileo group delays nor accounted for the satellite clock in the transmit
time. If P5 fails, the anomaly is not explained by those defects and stays
an open finding.

These criteria are not edited after the run. If a check turns out to be
badly posed, a new check is added under a new id and labelled post hoc.
