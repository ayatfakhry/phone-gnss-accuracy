"""Pre-registered checks: written down before the v0.2 run and evaluated mechanically."""
import copy
import json
import re
from pathlib import Path

import data

ROOT = Path(__file__).resolve().parents[1]


def test_document_and_code_list_the_same_checks():
    text = (ROOT / "PREREGISTRATION.md").read_text()
    ids = re.findall(r"^\| (P\d) \| ([^|]+) \|", text, flags=re.M)
    assert [(i, t.strip()) for i, t in ids] == data.PREREG


def test_pending_until_the_run_exists():
    assert all(p["status"] == "pending" for p in data.evaluate_prereg(None))
    if not (ROOT / "results/v0.2/summary.json").exists():
        assert all(p["status"] == "pending" for p in data.load()["prereg"])


def _fake():
    s = json.loads((ROOT / "results/v0.1/summary.json").read_text())
    s = copy.deepcopy(s)
    for r in s["sessions"]:
        r["klobuchar"] = True
        r["hatch_smoothed_fraction"] = 0.8
        r["spp_l1_gps"] = (r["spp_l1"] or 0) + 1.0 if r["spp_l1"] else None
    o = s["by_environment"]["open"]
    o["spp_l1_noiono"] = dict(o["spp_l1"], median=o["spp_l1"]["median"] + 1.0)
    o["smoothed"] = dict(o["spp_l1"], median=o["spp_l1"]["median"] - 0.1)
    return s


def test_all_pass_on_a_summary_built_to_pass():
    assert [p["status"] for p in data.evaluate_prereg(_fake())] == ["pass"] * 5


def test_failures_are_reported():
    s = _fake()
    s["sessions"][0]["klobuchar"] = False
    s["by_environment"]["open"]["smoothed"]["median"] = 99.0
    for r in s["sessions"]:
        if r["session"] == data.GALILEO_DAY and r["spp_l1"]:
            r["spp_l1_gps"] = r["spp_l1"] - 1.0
    st = {p["id"]: p["status"] for p in data.evaluate_prereg(s)}
    assert st["P1"] == "not evaluable" and st["P2"] == "fail" and st["P5"] == "fail"
