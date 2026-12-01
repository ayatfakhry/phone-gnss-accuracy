"""End to end on a synthetic session folder: RINEX obs, nav, SPAN and chipset NMEA, driver and merge."""
import json

import pytest

import merge
import run_analysis as ra
import synth


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("ds")
    sdir, brdc = synth.make_session(str(root))
    nav = ra.NavSource(brdc, None, str(root / "cache"), year=2023)
    return ra.analyze_session(sdir, nav, cache_dir=str(root / "cache"))["Pixel4"], root


def test_every_level_is_computed(run):
    e, _ = run
    for k in ("chipset", "spp_l1", "spp_l1_noiono", "spp_l1_gps", "smoothed", "iono_free"):
        assert e[k] is not None and e[k]["n"] > 100, k
    assert e["config"]["klobuchar"] and e["config"]["pipeline_version"] == "0.2.0"
    assert e["fix_rate_l1"] == 1.0 and e["fix_rate_gps"] == 1.0


def test_known_answers(run):
    e, _ = run
    assert e["chipset"]["horiz_rms"] == pytest.approx(1.5, abs=0.02)  # the offset built into the fake fix
    assert e["spp_l1"]["horiz_rms"] < 1.5  # 0.8 m code noise
    assert e["smoothed"]["horiz_rms"] < 0.5 * e["spp_l1"]["horiz_rms"]
    assert e["hatch_l1"]["smoothed"] > 10 * e["hatch_l1"]["reset"]
    assert e["cc_step_rms_gps"] == pytest.approx(0.8 * 2 ** 0.5, rel=0.25)


def test_matched_comparison(run):
    e, _ = run
    m = e["matched"]
    assert m["n"] == e["chipset"]["n"] and m["match_dt_median_s"] == 0.0


def test_iono_from_a_separate_file(tmp_path):
    sdir, brdc = synth.make_session(str(tmp_path), n=5)
    ephs, iono = synth.constellation()
    synth.write_nav(f"{brdc}/SYNT00XXX_S_20230730000_01D_MN.rnx", ephs, None)
    extra = tmp_path / "gps073.23n"
    extra.write_text(
        "     2              NAVIGATION DATA                         RINEX VERSION / TYPE\n"
        + "  " + "".join(f"{v:12.4E}".replace("E", "D") for v in iono["alpha"]) + "          ION ALPHA\n"
        + "  " + "".join(f"{v:12.4E}".replace("E", "D") for v in iono["beta"]) + "          ION BETA\n"
        + " " * 60 + "END OF HEADER\n")
    nav = ra.NavSource(brdc, str(tmp_path / "gps{doy:03d}.{yy}n"), str(tmp_path / "c"), year=2023)
    coeffs, src = nav.iono_for(73)
    assert src == "gps073.23n" and coeffs["alpha"] == pytest.approx(iono["alpha"], rel=1e-4)
    assert ra.NavSource(brdc, None, str(tmp_path / "c"), year=2023).iono_for(73)[0] is None


def test_merge_pools_runs(run, tmp_path):
    e, _ = run
    d = tmp_path / "v"
    d.mkdir()
    (d / "session_2023-03-14-US-MTV-1.json").write_text(json.dumps({"Pixel4": e}))
    (d / "session_2023-03-14-US-SF-1.json").write_text(json.dumps({"Pixel4": e}))
    merge.main([str(d)])
    s = json.loads((d / "summary.json").read_text())
    assert s["n_device_runs"] == 2 and s["pipeline_versions"] == ["0.2.0"]
    assert s["by_environment"]["urban"]["spp_l1"]["median"] == round(e["spp_l1"]["horiz_rms"], 3)
    assert s["matched"]["pairs"] == 2 * e["matched"]["n"]
    assert s["sessions"][0]["hatch_smoothed_fraction"] > 0.9


def test_cli_requires_paths(monkeypatch):
    monkeypatch.delenv("PHONEGNSS_DATA", raising=False)
    monkeypatch.delenv("PHONEGNSS_BRDC", raising=False)
    with pytest.raises(SystemExit):
        ra.main([])
