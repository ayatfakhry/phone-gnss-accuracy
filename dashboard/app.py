"""Interactive results explorer.

Run: streamlit run dashboard/app.py
Every value comes from dashboard/data.py, which reads the result files.
"""
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
import data  # noqa: E402

CHIP, RAW, GPS = "#00897b", "#c2571a", "#5b6bb5"

st.set_page_config(page_title="Phone GNSS accuracy", layout="wide")
D = data.load()
H, M = D["headline"], D["matched"]

st.title("How far off is a phone's position?")
st.caption(
    f"Google Android raw GNSS drives, 2020: {D['counts']['sessions']['value']} drives, "
    f"{D['counts']['device_runs']['value']} phone recordings. Truth: NovAtel SPAN 10 Hz. "
    "Numbers from the v0.1 run; see the code review tab for what v0.2 changes."
)

c = st.columns(4)
c[0].metric("Open sky, phone fix (median RMS)", f"{H['open_chipset']['value']:.2f} m")
c[1].metric("Open sky, raw L1 solution", f"{H['open_spp_l1']['value']:.2f} m")
c[2].metric("Urban, phone fix", f"{H['urban_chipset']['value']:.2f} m")
c[3].metric("Urban, raw L1 solution", f"{H['urban_spp_l1']['value']:.2f} m")

tabs = st.tabs(["Run by run", "When the fix breaks", "Galileo", "Code review", "Rerun checks", "All runs"])

runs = pd.DataFrame(D["runs"])

with tabs[0]:
    env = st.radio("Environment", ["All", "open", "urban"], horizontal=True, key="env")
    m = runs[runs["matched_n"] > 0]
    if env != "All":
        m = m[m["env"] == env]
    st.write(
        f"{M['pairs']['value']:,} matched pairs in {M['runs']['value']} runs. Median RMS "
        f"{M['chipset_median_rms']['value']:.2f} m (phone) and {M['spp_l1_median_rms']['value']:.2f} m (raw)."
    )
    long = m.melt(id_vars=["session", "device_label"], value_vars=["matched_chipset", "matched_spp"],
                  var_name="solution", value_name="rms")
    long["solution"] = long["solution"].map({"matched_chipset": "Phone fix", "matched_spp": "Raw L1"})
    long["run"] = long["session"] + " " + long["device_label"]
    order = m.sort_values("matched_spp").apply(lambda r: r["session"] + " " + r["device_label"], axis=1).tolist()
    chart = alt.Chart(long).mark_circle(size=70).encode(
        x=alt.X("rms:Q", title="RMS horizontal error (m)"),
        y=alt.Y("run:N", sort=order, title=None),
        color=alt.Color("solution:N", scale=alt.Scale(domain=["Phone fix", "Raw L1"], range=[CHIP, RAW])),
        tooltip=["run", "solution", alt.Tooltip("rms:Q", format=".2f")],
    )
    st.altair_chart(chart, use_container_width=True)

with tabs[1]:
    B = D["burst"]
    st.write(f"{B['session']}, {B['device']}: peak phone-fix error {B['chipset_max']['value']:.0f} m; "
             f"whole-drive RMS {B['chipset_rms']['value']:.2f} m (phone) and {B['spp_rms']['value']:.2f} m (raw).")
    cap = st.slider("Clip the vertical axis at (m)", 10, 150, 60, step=10)
    df = pd.concat([
        pd.DataFrame(B["chipset"], columns=["t", "err"]).assign(solution="Phone fix"),
        pd.DataFrame(B["spp_l1"], columns=["t", "err"]).assign(solution="Raw L1"),
    ])
    df["minutes"] = df["t"] / 60.0
    df["shown"] = df["err"].clip(upper=cap)
    st.altair_chart(alt.Chart(df).mark_line(strokeWidth=1.4).encode(
        x=alt.X("minutes:Q", title="minutes into the drive"),
        y=alt.Y("shown:Q", title="horizontal error (m)", scale=alt.Scale(domain=[0, cap])),
        color=alt.Color("solution:N", scale=alt.Scale(domain=["Phone fix", "Raw L1"], range=[CHIP, RAW])),
        tooltip=[alt.Tooltip("minutes:Q", format=".1f"), "solution", alt.Tooltip("err:Q", format=".2f")],
    ), use_container_width=True)

with tabs[2]:
    G = D["galileo"]
    st.write(f"Median RMS {G['median_gps']['value']:.2f} m with GPS only and {G['median_gps_gal']['value']:.2f} m "
             f"with GPS and Galileo; Galileo helped in {G['n_better']} of {G['n_runs']} recordings.")
    g = pd.DataFrame(G["runs"])
    g["run"] = g["session"] + " " + g["device_label"]
    gl = g.melt(id_vars=["run"], value_vars=["gps", "gps_gal"], var_name="set", value_name="rms")
    gl["set"] = gl["set"].map({"gps": "GPS only", "gps_gal": "GPS and Galileo"})
    st.altair_chart(alt.Chart(gl).mark_circle(size=80).encode(
        x=alt.X("rms:Q", title="RMS horizontal error (m)"), y=alt.Y("run:N", title=None),
        color=alt.Color("set:N", scale=alt.Scale(domain=["GPS only", "GPS and Galileo"], range=[GPS, RAW])),
        tooltip=["run", "set", alt.Tooltip("rms:Q", format=".2f")],
    ), use_container_width=True)

with tabs[3]:
    for a in D["audit"]:
        st.markdown(f"**{a['id']}. {a['what']}**  \n{a['effect']}  \n*Test: {a['evidence']}*")

with tabs[4]:
    for p in D["prereg"]:
        st.markdown(f"**{p['id']}. {p['title']}**: `{p['status']}`. {p['detail']}")
    if D["comparison"]:
        st.dataframe(pd.DataFrame(D["comparison"]), hide_index=True)

with tabs[5]:
    devs = ["All"] + sorted(runs["device_label"].unique())
    dev = st.selectbox("Phone", devs)
    t = runs if dev == "All" else runs[runs["device_label"] == dev]
    st.dataframe(t[["session", "device_label", "env", "chipset", "spp_l1", "fix_rate", "sats_l1"]],
                 hide_index=True, use_container_width=True)
    st.caption(f"{len(t)} of {len(runs)} runs")
