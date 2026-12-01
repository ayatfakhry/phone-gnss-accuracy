"""Dashboards: values come from the result files, nothing hard-coded, static page in sync."""
import json
import re
from pathlib import Path

import pytest

import build
import data

ROOT = Path(__file__).resolve().parents[1]
SOURCES = [ROOT / "dashboard" / f for f in ("app.py", "data.py", "build.py", "app.js", "template.html", "style.css")]


def s1():
    return json.loads((ROOT / "results/v0.1/summary.json").read_text())


def test_values_come_from_the_files():
    d, s = data.load(), s1()
    v2 = json.loads((ROOT / "results/v0.2/summary.json").read_text())
    for env in ("open", "urban"):
        for m in ("chipset", "spp_l1"):
            assert d["headline"][f"{env}_{m}"]["value"] == round(v2["by_environment"][env][m]["median"], 2)
            assert d["headline"][f"{env}_{m}"]["source"].startswith("results/v0.2/summary.json")
    assert d["matched"]["pairs"]["value"] == s["matched"]["pairs"]
    assert d["counts"]["device_runs"]["value"] == len(s["sessions"]) == len(d["runs"])
    assert [r["spp_l1"] for r in d["runs"]] == [r["spp_l1"] for r in s["sessions"]]
    sess = json.loads((ROOT / "results/v0.1/session_2020-08-06-US-MTV-2.json").read_text())["Pixel4"]
    assert d["burst"]["spp_rms"]["value"] == round(sess["spp_l1"]["horiz_rms"], 2)
    assert len(d["galileo"]["runs"]) == len(json.loads((ROOT / "results/v0.1/gps_only_subset.json").read_text()))


def test_every_value_names_its_source():
    def walk(o):
        if isinstance(o, dict):
            if set(o) == {"value", "source"}:
                file = o["source"].split(" :: ")[0]
                assert (ROOT / file).exists(), file
            else:
                for v in o.values():
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(data.load())


def test_no_result_numbers_hard_coded():
    s = s1()
    vals = []
    for env in s["by_environment"].values():
        for st in env.values():
            if st:
                vals += [st["median"], st["p68"], st["p95"], st["min"], st["max"]]
    m = s["matched"]
    vals += [m["chipset_median_rms"], m["spp_l1_median_rms"], m["chipset_median_p95"], m["spp_l1_median_p95"]]
    vals += [r["spp_l1"] for r in s["sessions"] if r["spp_l1"]]
    nums = {f"{v:.2f}" for v in vals}
    nums |= {f"{m['pairs']:,}", str(m["pairs"])}
    for path in SOURCES:
        text = path.read_text()
        found = sorted(n for n in nums if re.search(rf"(?<![\d.,]){re.escape(n)}(?![\d])", text))
        assert not found, f"{path.name} contains result numbers {found}"


def test_static_page_in_sync():
    assert build.render() == (ROOT / "docs/index.html").read_text(), \
        "docs/index.html is stale: run python dashboard/build.py"


def test_page_has_no_placeholders_left():
    html = (ROOT / "docs/index.html").read_text()
    assert not re.search(r"__[A-Z]+__", html)
    assert "TODO" not in html and "lorem" not in html.lower()


def test_streamlit_app_runs():
    t = pytest.importorskip("streamlit.testing.v1")
    at = t.AppTest.from_file(str(ROOT / "dashboard/app.py"), default_timeout=120).run()
    assert not at.exception
    s = json.loads((ROOT / "results/v0.2/summary.json").read_text())
    assert at.metric[0].value == f"{s['by_environment']['open']['chipset']['median']:.2f} m"
    assert at.metric[3].value == f"{s['by_environment']['urban']['spp_l1']['median']:.2f} m"
    at.radio[0].set_value("urban").run()
    at.slider[0].set_value(100).run()
    at.selectbox[0].set_value("Xiaomi Mi 8").run()
    assert not at.exception
