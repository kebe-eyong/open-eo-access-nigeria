"""
s2_access_cost.py

Estimate what it costs, in data volume, transfer time and money, to obtain
"free" Copernicus Sentinel-2 Level-2A imagery over an area of interest (AOI),
and compare a download-everything workflow with a cloud-side workflow that
only transfers finished results.

Companion code for the preprint:
  K. Eyong, "Free Data, Costly Access: Rethinking Open Earth Observation Data
  Policy for Africa, with Evidence from Nigeria" (2026).

What the script does
--------------------
1. Rebuilds the Sentinel-2 tiling grid around the AOI. Sentinel-2 L1C/L2A
   products are cut into tiles that follow the Military Grid Reference System
   (MGRS): one tile per 100 km x 100 km MGRS square, but each tile is
   109.8 km x 109.8 km so that neighbouring tiles overlap by 9.8 km. The
   tile's upper-left corner sits on the upper-left corner of its MGRS square.
2. Finds every tile that touches the AOI, then a near-minimal subset that
   still covers the whole AOI (greedy set cover on a regular point grid).
3. Converts tile counts into annual or seasonal data volumes, transfer times
   at measured Nigerian connection speeds, and data costs in naira.

Everything that is an assumption is a named constant below, with its source.
Change them and re-run to test your own scenario.

Usage
-----
python s2_access_cost.py \
    --countries ne_10m_admin_0_countries.geojson \
    --states ne_10m_admin_1_states_provinces.geojson \
    --outdir outputs

Boundary files: Natural Earth 1:10m Admin 0 and Admin 1 (public domain),
https://www.naturalearthdata.com
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass, asdict
from pathlib import Path

import geopandas as gpd
import mgrs
import numpy as np
import pandas as pd
from pyproj import CRS, Transformer
import shapely
from shapely import contains_xy
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

# ---------------------------------------------------------------------------
# Parameters (edit these to test other assumptions)
# ---------------------------------------------------------------------------

# Sentinel-2 tiling. ESA SentiWiki, "S2 Products": tiles of about 110 x 110 km
# on a 100 km step (UTM/WGS84). The EOPF Level-1C product specification gives
# 10,980 x 10,980 pixels at 10 m, i.e. an exact tile width of 109.8 km.
TILE_STEP_M = 100_000
TILE_SIZE_M = 109_800

# Nominal L2A product volume per tile. ESA lists "800 MB (each 110x110 km2)".
# The low/high values are this study's sensitivity range, not ESA figures.
TILE_GB_CENTRAL = 0.8
TILE_GB_LOW = 0.6
TILE_GB_HIGH = 1.0

# Revisit. Two Sentinel-2 satellites give a 5-day revisit at the equator.
REVISIT_DAYS = 5
ACQ_PER_YEAR = 365 / REVISIT_DAYS          # = 73
RAINY_SEASON_DAYS = 184                    # 1 May to 31 October
ACQ_PER_SEASON = RAINY_SEASON_DAYS / REVISIT_DAYS

# Measured connection speeds in Nigeria (Mbit/s).
SPEEDS_MBPS = {
    "Mobile median, 26 Mbit/s": 26.22,     # The Guardian (Nigeria), 2026
    "Fixed median, 34.5 Mbit/s": 34.47,    # Ookla, H1 2026 (satellite excluded)
    "Business fibre, 100 Mbit/s": 100.0,   # reference value
    "Campus / NREN, 1 Gbit/s": 1000.0,     # reference value
}

# Mobile data prices.
USD_PER_GB_MEDIAN = 0.23     # Broadband Genie (broadband.co.uk), Global Mobile Data
                             # Price League 2026: Nigeria median cost of 1 GB,
                             # data collected July 2026
NGN_PER_GB_SMALL_BUNDLE = 637.5  # TechCabal: average 1 GB bundle across four
                                 # operators, July 2025
NGN_PER_USD = 1380.0         # approx. CBN official (NFEM) rate, late Nov 2026
MIN_WAGE_NGN_MONTH = 70_000  # National Minimum Wage (Amendment) Act 2024

# Cloud-side output for the state scenario: one seasonal 10 m composite band
# stored as 16-bit integers, uncompressed (an upper bound), plus a small table.
OUTPUT_PIXEL_M = 10
OUTPUT_BYTES_PER_PIXEL = 2
STATS_TABLE_GB = 0.001       # LGA-level statistics, about 1 MB at most

# Equal-area projection for areas in Nigeria (Albers, standard parallels 5N/13N)
NIGERIA_AEA = CRS.from_proj4(
    "+proj=aea +lat_1=5 +lat_2=13 +lat_0=9 +lon_0=8.5 +datum=WGS84 +units=m +no_defs"
)
WGS84 = CRS.from_epsg(4326)

MGRS_BANDS = "CDEFGHJKLMNPQRSTUVWX"  # 8-degree latitude bands from 80S


def transform(project, geom):
    """Reproject a Shapely geometry with a pyproj Transformer.transform function."""
    return shapely.transform(geom, lambda xy: np.column_stack(project(xy[:, 0], xy[:, 1])))


# ---------------------------------------------------------------------------
# Sentinel-2 grid reconstruction
# ---------------------------------------------------------------------------

@dataclass
class Tile:
    tile_id: str
    zone: int
    band: str
    geometry_wgs84: Polygon


def utm_crs(zone: int) -> CRS:
    """WGS84 / UTM zone N (Nigeria is in the northern hemisphere)."""
    return CRS.from_epsg(32600 + zone)


def _densified(poly: Polygon, step: float) -> Polygon:
    """Add vertices so that curved edges survive reprojection."""
    return poly.segmentize(step)


def build_s2_tiles(aoi_wgs84) -> list[Tile]:
    """Return every Sentinel-2 tile (as a WGS84 polygon) whose footprint
    intersects the AOI."""
    minx, miny, maxx, maxy = aoi_wgs84.bounds
    zones = range(int((minx + 180) // 6) + 1, int((maxx + 180) // 6) + 2)
    bands = range(int((miny + 80) // 8), int((maxy + 80) // 8) + 1)
    converter = mgrs.MGRS()
    tiles: dict[str, Tile] = {}

    for zone in zones:
        to_utm = Transformer.from_crs(WGS84, utm_crs(zone), always_xy=True)
        to_geo = Transformer.from_crs(utm_crs(zone), WGS84, always_xy=True)
        lon0 = (zone - 1) * 6 - 180
        for b in bands:
            lat0 = b * 8 - 80
            gzd = _densified(box(lon0, lat0, lon0 + 6, lat0 + 8), 0.05)
            gzd_utm = transform(to_utm.transform, gzd)
            ex0, ny0, ex1, ny1 = gzd_utm.bounds
            for e in range(int(ex0 // TILE_STEP_M), int(ex1 // TILE_STEP_M) + 1):
                for n in range(int(ny0 // TILE_STEP_M), int(ny1 // TILE_STEP_M) + 1):
                    square = box(e * TILE_STEP_M, n * TILE_STEP_M,
                                 (e + 1) * TILE_STEP_M, (n + 1) * TILE_STEP_M)
                    inside = square.intersection(gzd_utm)
                    if inside.is_empty or inside.area < 1e6:  # ignore slivers < 1 km2
                        continue
                    top = (n + 1) * TILE_STEP_M
                    footprint = box(e * TILE_STEP_M, top - TILE_SIZE_M,
                                    e * TILE_STEP_M + TILE_SIZE_M, top)
                    footprint_geo = transform(to_geo.transform,
                                              _densified(footprint, 2_000))
                    if not footprint_geo.intersects(aoi_wgs84):
                        continue
                    # Name the tile from a point inside its own MGRS square.
                    p = transform(to_geo.transform, inside.representative_point())
                    tile_id = converter.toMGRS(p.y, p.x, MGRSPrecision=0)
                    tiles[tile_id] = Tile(tile_id, zone, MGRS_BANDS[b], footprint_geo)
    return list(tiles.values())


def greedy_cover(tiles: list[Tile], aoi_wgs84, spacing_m: float = 2_000) -> list[Tile]:
    """Pick a near-minimal set of tiles that covers the AOI.

    The AOI is sampled with points on a regular grid (default 2 km) in an
    equal-area projection; tiles are then chosen greedily, each time taking
    the tile that covers the most still-uncovered points."""
    to_aea = Transformer.from_crs(WGS84, NIGERIA_AEA, always_xy=True)
    aoi_aea = transform(to_aea.transform, aoi_wgs84)
    x0, y0, x1, y1 = aoi_aea.bounds
    xs, ys = np.meshgrid(np.arange(x0, x1, spacing_m), np.arange(y0, y1, spacing_m))
    xs, ys = xs.ravel(), ys.ravel()
    keep = contains_xy(aoi_aea, xs, ys)
    xs, ys = xs[keep], ys[keep]

    cover = {t.tile_id: contains_xy(transform(to_aea.transform, t.geometry_wgs84), xs, ys)
             for t in tiles}
    uncovered = np.ones(xs.size, dtype=bool)
    chosen: list[Tile] = []
    by_id = {t.tile_id: t for t in tiles}
    while uncovered.any():
        best = max(cover, key=lambda k: int((cover[k] & uncovered).sum()))
        gain = int((cover[best] & uncovered).sum())
        if gain == 0:
            break
        chosen.append(by_id[best])
        uncovered &= ~cover[best]
    return chosen


def area_km2(geom_wgs84) -> float:
    to_aea = Transformer.from_crs(WGS84, NIGERIA_AEA, always_xy=True)
    return transform(to_aea.transform, geom_wgs84).area / 1e6


# ---------------------------------------------------------------------------
# Volume, time and cost
# ---------------------------------------------------------------------------

def transfer_hours(volume_gb: float, mbps: float) -> float:
    """Best-case hours to move volume_gb at a sustained mbps (1 GB = 1e9 bytes)."""
    return volume_gb * 8e9 / (mbps * 1e6) / 3600


def describe_hours(h: float) -> str:
    if h * 3600 < 60:
        return f"{h * 3600:.0f} s"
    if h < 1:
        return f"{h * 60:.0f} min"
    if h < 48:
        return f"{h:.1f} h"
    return f"{h / 24:.1f} days"


@dataclass
class Scenario:
    name: str
    description: str
    volume_gb: float


def scenario_table(scenarios: list[Scenario]) -> pd.DataFrame:
    ngn_per_gb_median = USD_PER_GB_MEDIAN * NGN_PER_USD
    rows = []
    for s in scenarios:
        row = {"Scenario": s.name, "Volume (GB)": round(s.volume_gb, 2)}
        for label, mbps in SPEEDS_MBPS.items():
            h = transfer_hours(s.volume_gb, mbps)
            row[f"Hours @ {label}"] = round(h, 6)
            row[f"Time @ {label}"] = describe_hours(h)
        row["Cost NGN (median plan)"] = round(s.volume_gb * ngn_per_gb_median)
        row["Cost NGN (1 GB bundles)"] = round(s.volume_gb * NGN_PER_GB_SMALL_BUNDLE)
        row["Min-wage months (median plan)"] = round(
            s.volume_gb * ngn_per_gb_median / MIN_WAGE_NGN_MONTH, 2)
        row["Min-wage months (1 GB bundles)"] = round(
            s.volume_gb * NGN_PER_GB_SMALL_BUNDLE / MIN_WAGE_NGN_MONTH, 2)
        rows.append(row)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--countries", required=True, help="Natural Earth Admin 0 GeoJSON")
    ap.add_argument("--states", required=True, help="Natural Earth Admin 1 GeoJSON")
    ap.add_argument("--country", default="Nigeria")
    ap.add_argument("--state", default="Benue")
    ap.add_argument("--outdir", default="outputs")
    args = ap.parse_args()

    out = Path(args.outdir)
    out.mkdir(parents=True, exist_ok=True)

    countries = gpd.read_file(args.countries)
    states = gpd.read_file(args.states)
    country = unary_union(countries.loc[countries["ADMIN"] == args.country].geometry)
    state = unary_union(states.loc[(states["admin"] == args.country)
                                   & (states["name"] == args.state)].geometry)

    # Tiles for the whole country
    tiles_all = build_s2_tiles(country)
    tiles_min = greedy_cover(tiles_all, country)
    # Tiles for the state
    tiles_state_all = [t for t in tiles_all if t.geometry_wgs84.intersects(state)]
    tiles_state_min = greedy_cover(tiles_state_all, state, spacing_m=1_000)

    country_km2 = area_km2(country)
    state_km2 = area_km2(state)
    tile_km2 = (TILE_SIZE_M / 1000) ** 2

    # Scenario volumes
    nat = len(tiles_min) * ACQ_PER_YEAR * TILE_GB_CENTRAL
    sta = len(tiles_state_min) * ACQ_PER_SEASON * TILE_GB_CENTRAL
    one = len(tiles_state_min) * 3 * TILE_GB_CENTRAL
    cloud = (state_km2 * 1e6 / OUTPUT_PIXEL_M ** 2 * OUTPUT_BYTES_PER_PIXEL) / 1e9 + STATS_TABLE_GB

    scenarios = [
        Scenario("A. National archive, one year",
                 f"All {len(tiles_min)} tiles covering {args.country}, every acquisition for 12 months",
                 nat),
        Scenario(f"B. {args.state} State, one rainy season",
                 f"{len(tiles_state_min)} tiles, every acquisition from May to October",
                 sta),
        Scenario(f"C. {args.state} State, three clear dates",
                 f"{len(tiles_state_min)} tiles x 3 dates (one-off mapping)",
                 one),
        Scenario(f"D. {args.state} State, cloud-side analysis",
                 "Download only a 10 m seasonal composite (16-bit, uncompressed) and a statistics table",
                 cloud),
    ]
    table = scenario_table(scenarios)
    table.to_csv(out / "scenario_results.csv", index=False)

    # Sensitivity on the national scenario
    sens = []
    for label, gb in [("Tile 0.6 GB", TILE_GB_LOW), ("Tile 0.8 GB (ESA nominal)", TILE_GB_CENTRAL),
                      ("Tile 1.0 GB", TILE_GB_HIGH)]:
        for frac_label, frac in [("30% of acquisitions", 0.3), ("60% of acquisitions", 0.6),
                                 ("All acquisitions", 1.0)]:
            v = len(tiles_min) * ACQ_PER_YEAR * frac * gb
            sens.append({"Tile volume": label, "Acquisitions kept": frac_label,
                         "Volume (TB)": round(v / 1000, 2),
                         "Days @ fixed median": round(transfer_hours(v, SPEEDS_MBPS["Fixed median, 34.5 Mbit/s"]) / 24, 1),
                         "Cost NGN (median plan), millions": round(v * USD_PER_GB_MEDIAN * NGN_PER_USD / 1e6, 2)})
    pd.DataFrame(sens).to_csv(out / "sensitivity_national.csv", index=False)

    # Save tile lists and geometry for maps
    gpd.GeoDataFrame(
        {"tile_id": [t.tile_id for t in tiles_all],
         "in_min_cover": [t.tile_id in {m.tile_id for m in tiles_min} for t in tiles_all]},
        geometry=[t.geometry_wgs84 for t in tiles_all], crs=4326,
    ).to_file(out / "s2_tiles_nigeria.geojson", driver="GeoJSON")

    summary = {
        "country": args.country,
        "country_area_km2": round(country_km2),
        "tiles_intersecting_country": len(tiles_all),
        "tiles_minimal_cover_country": len(tiles_min),
        "tile_area_km2": round(tile_km2),
        "download_area_ratio_country": round(len(tiles_min) * tile_km2 / country_km2, 2),
        "state": args.state,
        "state_area_km2": round(state_km2),
        "tiles_intersecting_state": len(tiles_state_all),
        "tiles_minimal_cover_state": len(tiles_state_min),
        "download_area_ratio_state": round(len(tiles_state_min) * tile_km2 / state_km2, 2),
        "acq_per_year": ACQ_PER_YEAR,
        "acq_per_season": round(ACQ_PER_SEASON, 1),
        "ngn_per_gb_median_plan": round(USD_PER_GB_MEDIAN * NGN_PER_USD, 1),
        "ngn_per_gb_small_bundle": NGN_PER_GB_SMALL_BUNDLE,
        "scenarios": [asdict(s) for s in scenarios],
        "volume_reduction_B_to_D": round(sta / cloud, 1),
        "tile_ids_min_cover_country": sorted(t.tile_id for t in tiles_min),
        "tile_ids_min_cover_state": sorted(t.tile_id for t in tiles_state_min),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2))

    print(json.dumps({k: v for k, v in summary.items()
                      if not k.startswith("tile_ids")}, indent=2))
    with pd.option_context("display.max_columns", None, "display.width", 200):
        print(table[["Scenario", "Volume (GB)"] + [c for c in table.columns if c.startswith("Time @")]
                    + ["Cost NGN (median plan)", "Cost NGN (1 GB bundles)",
                       "Min-wage months (median plan)", "Min-wage months (1 GB bundles)"]])


if __name__ == "__main__":
    main()
