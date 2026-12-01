# Test fixtures

Small public files used by the tests. None of them come from the Google
smartphone dataset analysed by this project.

| file | what | source |
|---|---|---|
| `pixel6.23o` | RINEX 3 observations recorded by a Pixel 6 (48 epochs) | gnss_lib_py unit-test data, Stanford NAV Lab, MIT licence (`LICENSE-gnss_lib_py`) |
| `BRDC00WRD_S_20230730000_01D_MN.rnx` | merged broadcast navigation, 2023-03-14, excerpt | BKG IGS archive, via gnss_lib_py unit-test data |
| `BRDM00DLR_S_20230730000_01D_MN.rnx` | merged broadcast navigation with ionosphere header, 2023-03-14, excerpt | DLR/IGS MGEX, via gnss_lib_py unit-test data |
| `brdc1370.20n` | IGS GPS broadcast file, 2020-05-16, excerpt (RINEX 2 ionosphere header) | NASA CDDIS, via gnss_lib_py unit-test data |
| `COD0OPSRAP_20230730000_01D_05M_ORB.SP3` | CODE rapid precise orbits, 2023-03-14, excerpt | CODE / IGS, via gnss_lib_py unit-test data |
| `COD0OPSRAP_20230730000_01D_30S_CLK.CLK` | CODE rapid precise clocks, 2023-03-14, excerpt | CODE / IGS, via gnss_lib_py unit-test data |

IGS data and products are openly available under the IGS data policy.
