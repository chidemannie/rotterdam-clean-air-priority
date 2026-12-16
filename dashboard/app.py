"""Explore the CSV outputs of the Rotterdam reproducibility workflow."""
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st


ROOT = Path(__file__).resolve().parents[1]
LABELS = {
    "baseline": "Baseline joint screen",
    "canopy_100m": "100 m canopy",
    "canopy_500m": "500 m canopy",
    "district": "District scale",
    "area_split": "Fractional boundary allocation",
    "exposure_only": "NO₂ only",
    "fixed_budget": "Population budget",
    "park": "Historical park proximity",
}


def read_table(filename):
    return pd.read_csv(source / filename)


st.set_page_config(page_title="Rotterdam clean-air priorities", layout="wide")
st.title("Rotterdam clean-air priorities")
st.caption("Planetary Health Design Lab · 2024 baseline analysis")
generated = ROOT / "results"
required = ("Rotterdam_priority_area_results.csv", "Rotterdam_priority_comparison.csv",
            "Rotterdam_park_proximity_by_buurt.csv", "Rotterdam_Tail_Sensitivity_5_to_100.csv",
            "Rotterdam_Corridor_Empirical_Check.csv", "Rotterdam_residential_grid.csv")
source = generated if all((generated / name).is_file() for name in required) else ROOT / "expected"
st.caption("Source: freshly generated results" if source == generated else
           "Source: repository reference tables. Run bash run.sh to view your own results.")

area_table = read_table(required[0])
comparison = read_table(required[1]).set_index("specification")
parks = read_table(required[2]).rename(columns={"buurtcode": "area_code", "buurt": "area_name",
                                              "mean_park_distance_m": "canopy_pct"})
parks["status"] = "eligible"
parks.loc[parks.ses.isna(), "status"] = "missing_SES"
parks.loc[parks.park_selected.eq(1), "status"] = "selected"
specs = {key: {"label": LABELS[key], "rows": frame,
               "cut": tuple(comparison.loc[key, ["no2_cut", "canopy_cut", "ses_cut"]])}
         for key, frame in area_table.groupby("specification", sort=False)}
specs["park"] = {"label": LABELS["park"], "rows": parks, "cut": (None, None, None)}
scenario = st.selectbox("Screening scenario", list(specs),
                        format_func=lambda key: specs[key]["label"])
current = specs[scenario]
areas = pd.DataFrame(current["rows"])
for field in ("population", "no2_ug_m3", "canopy_pct", "ses"):
    areas[field] = pd.to_numeric(areas[field], errors="coerce")
selected = areas.status.eq("selected")
missing = areas.status.eq("missing_SES")
metrics = st.columns(4)
for col, label, value in zip(metrics,
        ["Areas screened", "Areas selected", "Residents selected", "Residents with unavailable SES"],
        [(~missing).sum(), selected.sum(), areas.loc[selected, "population"].sum(),
         areas.loc[missing, "population"].sum()]):
    col.metric(label, f"{value:,.2f}".rstrip("0").rstrip(".") if value % 1 else f"{value:,.0f}")

is_park = scenario == "park"
no2, greenness, ses = current["cut"]
green_title = "Park distance (m)" if is_park else "Canopy (%)"
if scenario == "fixed_budget":
    st.caption("Areas ranked on all three measures to target approximately 10% of eligible residents.")
elif scenario == "exposure_only":
    st.caption(f"NO₂ ≥ {no2:.2f} µg/m³ among areas with an available SES score.")
elif is_park:
    st.caption("Upper population-weighted tail of historical park distance, with baseline NO₂ and SES cutoffs.")
else:
    green_cut = f"canopy ≤ {greenness:.2f}%"
    st.caption(f"NO₂ ≥ {no2:.2f} µg/m³, {green_cut}, SES-WOA ≤ {ses:.3f}.")

map_panel, results = st.columns([1, 1.5])
names = areas.set_index("area_code").area_name
with map_panel:
    st.subheader("Residential grid")
    focus = st.selectbox("Highlight an area", [""] + sorted(names.index, key=lambda code: names[code]),
                         format_func=lambda code: names[code] if code else "No highlight")
    if source == generated or (source / "Rotterdam_residential_map_grid.csv").is_file():
        grid_file = required[-1] if source == generated else "Rotterdam_residential_map_grid.csv"
        grid = read_table(grid_file)
        codes = grid.wijk if scenario.startswith("district") else grid.buurt
        styles = codes.map(areas.set_index("area_code").status).fillna("missing_SES")
        if scenario == "area_split":
            styles.loc[grid.selected_share_area_split.gt(0)] = "selected"
        if focus:
            styles.loc[codes.eq(focus)] = "highlight"
        fig, ax = plt.subplots(figsize=(8, 4))
        for key, color, label in [
            ("eligible", "#cbd7d7", "Other eligible cells"),
            ("missing_SES", "#647983", "SES unavailable"),
            ("selected", "#168b82", "Selected"),
            ("highlight", "#cc831f", "Highlighted area"),
        ]:
            layer = grid.loc[styles.eq(key)]
            if len(layer):
                ax.scatter(layer.x, layer.y, s=5, color=color, label=label, linewidths=0)
        ax.set_aspect("equal")
        ax.set_axis_off()
        ax.legend(loc="lower left", frameon=False, fontsize=8)
        st.pyplot(fig)
        plt.close(fig)
    else:
        st.info("Generate the residential grid with bash run.sh to display the map.")

with results:
    st.subheader("Area results")
    query = st.text_input("Search area name or CBS code").strip()
    selected_only = st.checkbox("Show selected only")
    show = areas.area_name.str.contains(query, case=False, regex=False) | areas.area_code.str.contains(query, case=False, regex=False)
    if selected_only:
        show &= selected
    table = areas.loc[show].assign(selected_first=selected).sort_values(
        ["selected_first", "area_name"], ascending=[False, True])
    table = table[["area_name", "area_code", "population", "no2_ug_m3", "canopy_pct", "ses", "status"]].rename(columns={
        "area_name": "Area", "area_code": "CBS code", "population": "Residents",
        "no2_ug_m3": "NO₂ (µg/m³)", "canopy_pct": green_title, "ses": "SES-WOA", "status": "Status"})
    table["Status"] = table["Status"].map({"eligible": "Eligible", "selected": "Selected",
                                         "missing_SES": "SES unavailable"})
    st.dataframe(table.round(3), hide_index=True)
    st.download_button("Download filtered results", table.to_csv(index=False).encode("utf-8-sig"),
                       file_name="Rotterdam_filtered_results.csv", mime="text/csv")

st.subheader("Tail cutoff sensitivity")
tails = read_table(required[3]).set_index("tail_pct")
st.line_chart(tails["selected_residents"], x_label="Tail cutoff (%)", y_label="Selected residents")
st.dataframe(tails.reset_index(), hide_index=True)
st.subheader("Candidate corridor measurements")
st.dataframe(read_table(required[4]), hide_index=True)
st.caption("Historical park proximity measures straight-line distance to 2017 park polygons. "
           "Split-cell resident counts use area allocation.")
