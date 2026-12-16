"""Map the first tail cutoff at which each Rotterdam buurt qualifies."""
import argparse
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import Normalize
from matplotlib.path import Path as PlotPath
from matplotlib.patches import Patch, PathPatch
from osgeo import ogr


def polygon_paths(geometry):
    """Create paths for polygons, with opposite winding for interior rings."""
    kind = geometry.GetGeometryName()
    if kind in {"MULTIPOLYGON", "GEOMETRYCOLLECTION"}:
        for child in geometry:
            yield from polygon_paths(child)
    elif kind == "POLYGON":
        rings = []
        for index, ring in enumerate(geometry):
            points = [(x, y) for x, y, *_ in ring.GetPoints()]
            signed_area = sum(x * ny - nx * y for (x, y), (nx, ny) in zip(points, points[1:]))
            if (signed_area > 0) != (index == 0):
                points.reverse()
            rings.append(PlotPath(points, closed=True))
        if rings:
            yield PlotPath.make_compound_path(*rings)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tails", type=Path, default=Path("results/Rotterdam_Tail_Sensitivity_5_to_100.csv"))
    parser.add_argument("--boundaries", type=Path, default=Path("data/raw/WijkBuurtkaart_2024_v3.zip"))
    parser.add_argument("--output", type=Path, default=Path("results/Rotterdam_First_Qualifying_Cutoff_Map.png"))
    args = parser.parse_args()

    with args.tails.open(encoding="utf-8-sig", newline="") as stream:
        rows = sorted(csv.DictReader(stream), key=lambda row: int(row["tail_pct"]))
    if [int(row["tail_pct"]) for row in rows] != list(range(5, 101, 5)):
        parser.error("The tail CSV must include every 5% step from 5% to 100%.")
    first = {}
    for row in rows:
        for code in row["selected_area_codes"].split("|"):
            if code.strip():
                first.setdefault(code.strip(), int(row["tail_pct"]))

    ogr.UseExceptions()
    with TemporaryDirectory() as temporary, ZipFile(args.boundaries) as archive:
        member = next(name for name in archive.namelist() if name.lower().endswith(".gpkg"))
        draw_map(archive.extract(member, temporary), first, args.output, parser)


def draw_map(boundaries, first, output, parser):
    dataset = ogr.Open(boundaries)
    layer = dataset.GetLayerByName("buurten")
    layer.SetAttributeFilter("gemeentecode='GM0599' AND water='NEE'")

    fig, ax = plt.subplots(figsize=(12, 6.5), layout="constrained")
    norm = Normalize(vmin=5, vmax=100)
    palette = plt.get_cmap("Blues_r")
    grey = "#c8cbd1"
    unmatched = set(first)
    for feature in layer:
        code = feature["buurtcode"]
        unmatched.discard(code)
        color = palette(0.10 + 0.72 * norm(first[code])) if code in first else grey
        for path in polygon_paths(feature.GetGeometryRef().MakeValid()):
            ax.add_patch(PathPatch(path, facecolor=color, edgecolor="white", linewidth=0.3))
    if unmatched:
        parser.error(f"Boundary data missing these selected buurt codes: {sorted(unmatched)}")

    ax.autoscale_view()
    ax.set_aspect("equal")
    ax.set_axis_off()
    ax.set_title("Rotterdam neighbourhoods by first qualifying cutoff", loc="left", weight="bold")
    ax.legend(handles=[Patch(facecolor=grey, label="Outside eligible analysis")], loc="lower left", frameon=False)
    scale = matplotlib.colors.LinearSegmentedColormap.from_list("cutoff", palette([0.10, 0.82]))
    bar = fig.colorbar(plt.cm.ScalarMappable(norm=norm, cmap=scale), ax=ax, shrink=0.68, pad=0.02)
    bar.set_ticks([5, 20, 40, 60, 80, 100])
    bar.set_label("First qualifying tail cutoff (%)")
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=250, bbox_inches="tight")
    print(f"Saved {output} with {len(first)} eligible neighbourhoods.")
    if "BU05991086" in first:
        print(f"Afrikaanderwijk first qualified at {first['BU05991086']}%.")


if __name__ == "__main__":
    main()
