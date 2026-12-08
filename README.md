# Free Sentinel-2 data, real download costs: Nigeria

Code and results for the preprint *Free Data, Costly Access: Rethinking Open Earth Observation Data Policy for Africa, with Evidence from Nigeria* (Kebe Eyong, 2026).

Copernicus Sentinel-2 imagery has no licence fee. Getting it onto a computer in Nigeria still takes time and money. This repository counts the Sentinel-2 tiles needed to cover Nigeria and one state (Benue), turns the counts into data volumes, and works out how long the download takes on measured Nigerian connection speeds and what it costs on mobile data. It then compares that with a cloud-side workflow, where the processing happens next to the archive and only the finished product is downloaded.

## Results in brief

| Scenario | Volume | Time at the fixed-broadband median (34.5 Mbit/s) | Cost at the median mobile price (NGN) |
|---|---|---|---|
| A. All of Nigeria, every Level-2A acquisition for one year | 7.18 TB | 19.3 days | 2.28 million |
| B. Benue State, every acquisition in one rainy season (May to October) | 177 GB | 11.4 hours | 56,066 |
| C. Benue State, three clear dates | 14.4 GB | 56 minutes | 4,571 |
| D. Benue State, cloud-side: one 10 m seasonal composite plus a statistics table | 0.63 GB | 2 minutes | 200 |

* Nigeria (about 907,500 km² in the equal-area projection used here) needs 123 Sentinel-2 tiles for full coverage; 162 tiles touch the country.
* Benue State needs 6 tiles, which together cover 2.3 times the state's area.
* Scenario D moves about 280 times less data than scenario B for the same seasonal question.
* Scenario A at the median mobile price equals about 33 months of the national minimum wage (NGN 70,000 a month).

Full tables are in `outputs/scenario_results.csv` (all four connection speeds and both price points) and `outputs/sensitivity_national.csv` (tile size and cloud-filtering sensitivity for scenario A).

## What is in the repository

```
src/s2_access_cost.py   rebuilds the Sentinel-2 tile grid, finds the tiles, computes volumes, times and costs
src/make_figures.py     draws Figures 1 to 3 of the preprint from the outputs
src/get_data.py         downloads the Natural Earth boundary files into data/
outputs/                the results used in the preprint (CSV, JSON, GeoJSON, PNG)
data/                   empty until you run get_data.py
```

## How to run it

Tested with Python 3.13, geopandas 1.2.1, shapely 2.2.0, pyproj 3.8.0, numpy 2.5.3, pandas 3.0.5, matplotlib 3.11.2 and mgrs 1.7.1. Older versions listed in `requirements.txt` should also work.

```bash
pip install -r requirements.txt
python src/get_data.py

python src/s2_access_cost.py \
    --countries data/ne_10m_admin_0_countries.geojson \
    --states data/ne_10m_admin_1_states_provinces.geojson \
    --outdir outputs

python src/make_figures.py \
    --outputs outputs \
    --countries data/ne_10m_admin_0_countries.geojson \
    --states data/ne_10m_admin_1_states_provinces.geojson
```

On Windows, put each command on one line (or replace `\` with `^` in Command Prompt). Each script finishes in a few seconds on an ordinary laptop.

To run it for another state, add `--state Kano` (or any other name as spelled in Natural Earth, for example `Federal Capital Territory`). The `--country` option works the same way for other countries, but the equal-area projection in the script is centred on Nigeria, so change `NIGERIA_AEA` before using it far from West Africa.

## Assumptions and where they come from

Every assumption is a named constant near the top of `src/s2_access_cost.py`. Change one and re-run to test your own case.

| Parameter | Value | Source |
|---|---|---|
| Tile grid | 109.8 km tiles on the 100 km MGRS grid, UTM/WGS84 | ESA SentiWiki, "S2 Products" (100 km step, about 110 km tiles); EOPF Level-1C specification (10,980 pixels at 10 m) |
| Level-2A volume per tile | 0.8 GB (sensitivity range 0.6 to 1.0 GB) | ESA Sentinel Online, Collection 1 Level-2A product page ("800 MB each 110x110 km²"); the range is this study's choice |
| Revisit | 5 days, so 73 acquisitions a year and 36.8 from May to October | ESA, two-satellite constellation at the equator |
| Mobile median download speed | 26.22 Mbit/s | The Guardian (Nigeria), 2026 |
| Fixed broadband median download speed | 34.47 Mbit/s | Ookla, first half of 2026, satellite excluded |
| Reference speeds | 100 Mbit/s business fibre, 1 Gbit/s campus or research network | Round values for comparison |
| Median price of 1 GB of mobile data | USD 0.23 | Broadband Genie, Global Mobile Data Price League 2026 (broadband.co.uk), data collected July 2026 |
| Average price of a 1 GB bundle | NGN 637.50 | TechCabal, 2025 (average across four operators) |
| Exchange rate | NGN 1,380 per USD | Approximate official rate, late November 2026 |
| National minimum wage | NGN 70,000 a month | National Minimum Wage (Amendment) Act 2024 |
| Cloud-side output | one 10 m band, 16-bit, uncompressed, plus about 1 MB of tables | Deliberate upper bound |

Transfer times are best cases: they assume the link runs at the median speed for the whole download, with no throttling, outages, failed downloads or retries. Real downloads take longer.

## How the tile grid is rebuilt

Sentinel-2 Level-1C and Level-2A products are cut into tiles that follow the Military Grid Reference System (MGRS). Each tile is anchored on the upper-left corner of a 100 km MGRS square but measures 109.8 km on a side, so neighbouring tiles overlap by 9.8 km. The script rebuilds these footprints from that rule in each UTM zone, names them with the `mgrs` package, keeps every tile that touches the area of interest, and then picks a near-minimal covering set with a greedy set cover on a 2 km point grid (1 km for the state).

The grid is rebuilt from the rule rather than read from ESA's official tiling-grid KML file. Checking the tile list against that file is a useful first contribution if you want one.

## Data

Country and state boundaries come from Natural Earth (1:10m Admin 0 and Admin 1), which is in the public domain. They are downloaded by `get_data.py` and not stored here. No satellite imagery is downloaded by this code.

## Citing

If you use this code or its numbers, please cite the preprint:

> K. Eyong, "Free Data, Costly Access: Rethinking Open Earth Observation Data Policy for Africa, with Evidence from Nigeria," preprint, 2026.

`CITATION.cff` has the same details in machine-readable form.

## Licence

Code: MIT (see `LICENSE`). The figures and tables in `outputs/` may be reused with attribution to the preprint.
