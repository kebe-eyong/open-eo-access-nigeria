"""
make_figures.py

Draws the three figures used in the preprint from the outputs of
s2_access_cost.py:

  fig1_tiles_map.png      Sentinel-2 tiles needed to cover Nigeria and Benue State
  fig2_transfer_time.png  best-case transfer time for each scenario and link speed
  fig3_framework.png      the five-layer access framework (diagram)

Usage
-----
python make_figures.py --outputs outputs \
    --countries ne_10m_admin_0_countries.geojson \
    --states ne_10m_admin_1_states_provinces.geojson
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")  # draw to files, no display needed

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch, Patch, Rectangle
import matplotlib.patheffects as pe
from shapely.geometry import LineString
from shapely.ops import unary_union

# Palette (validated with the dataviz skill's validator; light surface)
SURFACE = "#ffffff"
INK = "#191919"
INK_2 = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
BLUE = "#257de0"        # categorical slot 1
ORANGE = "#f47230"      # categorical slot 2
DARK_BLUE = "#0f4a96"   # blue ramp step 650
LAND = "#efefef"
SPEED_RAMP = ["#84b9f3", "#338ced", "#1b64be", "#0e3d7e"]  # ordinal, light -> dark

plt.rcParams.update({
    "font.family": ["Liberation Sans", "Arial", "DejaVu Sans"],
    "font.size": 8.5,
    "axes.edgecolor": AXIS,
    "axes.labelcolor": INK_2,
    "xtick.color": INK_2,
    "ytick.color": INK_2,
    "axes.linewidth": 0.8,
    "savefig.dpi": 300,
    "savefig.facecolor": SURFACE,
})

WIDTH_IN = 6.3   # A4 text width with 2.5 cm margins


# ---------------------------------------------------------------------------
def fig_framework(path: Path) -> None:
    layers = [
        ("L1", "Rights",
         "Legal permission to obtain, reuse, adapt and sell products built on\nthe data: licence terms, attribution, narrow security exceptions."),
        ("L2", "Availability",
         "An archive that can be searched and trusted: catalogue, metadata,\nanalysis-ready processing, open formats and machine access (APIs)."),
        ("L3", "Delivery",
         "A path for data or computation to reach the user at a bearable cost:\nbandwidth, price per gigabyte, nearby hosting, cloud, broadcast."),
        ("L4", "Capability",
         "People and tools that turn pixels into information: skills, software,\ncompute and ground-truth data for validation."),
        ("L5", "Demand",
         "Someone who pays for the result: public procurement of services,\nanchor customers and private markets for downstream products."),
    ]
    fig = plt.figure(figsize=(WIDTH_IN, 3.45))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 100)
    ax.set_ylim(1.0, 56.4)
    ax.axis("off")

    band_h, gap, x0, w = 9.2, 1.6, 1.0, 71.0
    y = 2.0
    ys = []
    for i, (code, name, desc) in enumerate(layers):
        accent = BLUE if i < 2 else ORANGE
        ax.add_patch(FancyBboxPatch((x0, y), w, band_h,
                                    boxstyle="round,pad=0,rounding_size=1.2",
                                    facecolor="#f6f6f6", edgecolor="none"))
        ax.add_patch(Rectangle((x0, y), 1.3, band_h, facecolor=accent, edgecolor="none"))
        ax.text(x0 + 3.2, y + band_h / 2, code, ha="left", va="center",
                fontsize=9, fontweight="bold", color=INK_2)
        ax.text(x0 + 8.0, y + band_h / 2, name, ha="left", va="center",
                fontsize=9.5, fontweight="bold", color=INK)
        ax.text(x0 + 20.0, y + band_h / 2, desc, ha="left", va="center",
                fontsize=7.1, color=INK, linespacing=1.35)
        ys.append((y, y + band_h))
        y += band_h + gap

    def bracket(y_lo, y_hi, colour, text):
        xb = x0 + w + 1.8
        ax.plot([xb, xb + 1.2, xb + 1.2, xb], [y_lo + 0.4, y_lo + 0.4, y_hi - 0.4, y_hi - 0.4],
                color=colour, lw=1.6, solid_capstyle="round")
        ax.text(xb + 2.8, (y_lo + y_hi) / 2, text, ha="left", va="center",
                fontsize=7.6, color=INK, linespacing=1.35)

    bracket(ys[0][0], ys[1][1], BLUE,
            "What a Landsat- or\nCopernicus-style open\nlicence and archive\nsettle directly")
    bracket(ys[2][0], ys[4][1], ORANGE,
            "What decides whether\nfree data grow into\na data economy")
    fig.savefig(path, bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)


# ---------------------------------------------------------------------------
def fig_tiles_map(path: Path, outputs: Path, countries: Path, states: Path) -> None:
    summary = json.loads((outputs / "summary.json").read_text())
    tiles = gpd.read_file(outputs / "s2_tiles_nigeria.geojson")
    a0 = gpd.read_file(countries)
    a1 = gpd.read_file(states)
    ng = gpd.GeoSeries([unary_union(a0.loc[a0["ADMIN"] == "Nigeria"].geometry)], crs=4326)
    benue = a1.loc[(a1["admin"] == "Nigeria") & (a1["name"] == summary["state"])]
    neighbours = a0.loc[a0["ADMIN"].isin(["Benin", "Niger", "Chad", "Cameroon"])]
    min_tiles = tiles.loc[tiles["in_min_cover"]]
    state_ids = set(summary["tile_ids_min_cover_state"])
    state_tiles = tiles.loc[tiles["tile_id"].isin(state_ids)]

    fig, ax = plt.subplots(figsize=(WIDTH_IN, 5.35))
    ax.set_facecolor(SURFACE)
    neighbours.plot(ax=ax, facecolor="#f8f8f8", edgecolor="#dddddd", linewidth=0.5)
    ng.plot(ax=ax, facecolor=LAND, edgecolor=INK_2, linewidth=0.8, zorder=2)
    benue.plot(ax=ax, facecolor=ORANGE, edgecolor="none", alpha=0.85, zorder=3)
    min_tiles.boundary.plot(ax=ax, color=BLUE, linewidth=0.45, alpha=0.9, zorder=4)
    state_tiles.boundary.plot(ax=ax, color=DARK_BLUE, linewidth=1.3, zorder=5)

    xmin, xmax, ymin, ymax = 1.6, 15.6, 3.2, 14.9
    for lon in (6, 12):
        ax.plot([lon, lon], [ymin, ymax], color=AXIS, lw=0.8, zorder=1.5)
    ax.plot([xmin, xmax], [8, 8], color=AXIS, lw=0.8, zorder=1.5)
    halo = [pe.withStroke(linewidth=2.6, foreground="white")]
    for lon, label in ((3.0, "UTM zone 31"), (9.0, "UTM zone 32"), (13.8, "UTM zone 33")):
        ax.text(lon, ymax - 0.25, label, ha="center", va="top", fontsize=7.5, color=INK_2,
                path_effects=halo, zorder=6)
    ax.text(xmax - 0.1, 8.12, "8°N: MGRS band P above, band N below", ha="right",
            va="bottom", fontsize=7, color=INK_2, path_effects=halo, zorder=6)
    c = benue.geometry.iloc[0].representative_point()
    ax.annotate(f"{summary['state']} State", xy=(c.x, c.y), xytext=(c.x + 2.6, c.y - 2.0),
                fontsize=8.5, fontweight="bold", color=INK, path_effects=halo,
                arrowprops=dict(arrowstyle="-", color=INK, lw=0.7), zorder=7)
    for name, (lat, lon) in {"Lagos": (6.45, 3.40), "Abuja": (9.06, 7.49), "Kano": (12.0, 8.52)}.items():
        ax.plot(lon, lat, "o", ms=4.2, color=INK, mec="white", mew=1.2, zorder=6)
        ax.text(lon + 0.18, lat + 0.12, name, fontsize=7.5, color=INK, path_effects=halo, zorder=7)

    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    ax.set_aspect("equal")
    ax.set_xticks(range(2, 16, 2))
    ax.set_yticks(range(4, 15, 2))
    ax.set_xticklabels([f"{t}°E" for t in range(2, 16, 2)], fontsize=7)
    ax.set_yticklabels([f"{t}°N" for t in range(4, 15, 2)], fontsize=7)
    for s in ax.spines.values():
        s.set_color(AXIS)
        s.set_linewidth(0.6)

    handles = [
        Line2D([0], [0], color=BLUE, lw=1.0,
               label=f"Sentinel-2 tile, minimal set covering Nigeria (n = {summary['tiles_minimal_cover_country']})"),
        Line2D([0], [0], color=DARK_BLUE, lw=1.6,
               label=f"Tiles needed for {summary['state']} State (n = {summary['tiles_minimal_cover_state']})"),
        Patch(facecolor=ORANGE, alpha=0.85, label=f"{summary['state']} State"),
        Line2D([0], [0], color=AXIS, lw=1.0, label="UTM zone and MGRS band boundaries"),
    ]
    ax.set_xlabel("")
    ax.set_ylabel("")
    fig.legend(handles=handles, loc="lower center", ncol=2, fontsize=7.2, frameon=False,
               bbox_to_anchor=(0.5, -0.005), handlelength=2.2, columnspacing=2.0)
    fig.subplots_adjust(bottom=0.12)
    fig.savefig(path, bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)


# ---------------------------------------------------------------------------
def fig_transfer_time(path: Path, outputs: Path) -> None:
    df = pd.read_csv(outputs / "scenario_results.csv")
    hour_cols = [c for c in df.columns if c.startswith("Hours @ ")]
    labels = [c.replace("Hours @ ", "") for c in hour_cols]
    names = {
        0: "A. National archive, 1 year",
        1: "B. Benue State, rainy season",
        2: "C. Benue State, 3 clear dates",
        3: "D. Benue State, cloud-side outputs",
    }

    def vol(gb: float) -> str:
        return f"{gb / 1000:.1f} TB" if gb >= 1000 else (f"{gb:.0f} GB" if gb >= 10 else f"{gb:.1f} GB")

    fig, ax = plt.subplots(figsize=(WIDTH_IN, 3.1))
    ticks = [10 / 3600, 1 / 60, 1, 24, 24 * 7, 24 * 30]
    tick_labels = ["10 s", "1 minute", "1 hour", "1 day", "1 week", "1 month"]
    for t in ticks:
        ax.axvline(t, color=GRID, lw=0.8, zorder=0)

    n = len(df)
    for i, row in df.iterrows():
        yy = n - 1 - i
        values = [row[c] for c in hour_cols]
        ax.plot([min(values), max(values)], [yy, yy], color=AXIS, lw=1.0, zorder=1)
        for j, v in enumerate(values):
            ax.plot(v, yy, "o", ms=8, color=SPEED_RAMP[j], mec="white", mew=1.6, zorder=3)
        if i in (0, 1):
            slow, fast = max(values), min(values)

            def fmt(h):
                return f"{h / 24:.0f} days" if h >= 48 else (f"{h:.0f} h" if h >= 2 else f"{h * 60:.0f} min")

            ax.text(slow * 1.35, yy, fmt(slow), va="center", ha="left", fontsize=7.5, color=INK)
            ax.text(fast / 1.35, yy, fmt(fast), va="center", ha="right", fontsize=7.5, color=INK)

    ax.set_xscale("log")
    ax.set_xlim(2 / 3600, 24 * 120)
    ax.set_xticks(ticks)
    ax.set_xticklabels(tick_labels)
    ax.minorticks_off()
    ax.set_yticks(range(n))
    ax.set_yticklabels([f"{names[i]}  ({vol(df.loc[i, 'Volume (GB)'])})" for i in range(n)][::-1],
                       color=INK, fontsize=8)
    ax.set_ylim(-0.6, n - 0.4)
    ax.set_xlabel("Best-case transfer time at a sustained link rate (log scale)", fontsize=8)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.tick_params(axis="y", length=0)

    handles = [Line2D([0], [0], marker="o", ls="none", ms=7, color=SPEED_RAMP[j], mec="white",
                      mew=1.2, label=labels[j]) for j in range(len(labels))]
    ax.legend(handles=handles, ncol=4, loc="lower left", bbox_to_anchor=(0, 1.02),
              fontsize=7.2, frameon=False, handletextpad=0.3, columnspacing=1.2)
    fig.savefig(path, bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--outputs", default="outputs")
    ap.add_argument("--countries", required=True)
    ap.add_argument("--states", required=True)
    args = ap.parse_args()
    out = Path(args.outputs)
    fig_framework(out / "fig3_framework.png")
    fig_tiles_map(out / "fig1_tiles_map.png", out, Path(args.countries), Path(args.states))
    fig_transfer_time(out / "fig2_transfer_time.png", out)
    print("figures written to", out)


if __name__ == "__main__":
    main()
