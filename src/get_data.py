"""
get_data.py

Download the two Natural Earth boundary files the analysis needs into data/.
Natural Earth data are in the public domain (https://www.naturalearthdata.com).

Usage:  python src/get_data.py
"""

from pathlib import Path
from urllib.request import urlopen

BASE = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/"
FILES = ["ne_10m_admin_0_countries.geojson", "ne_10m_admin_1_states_provinces.geojson"]

data_dir = Path(__file__).resolve().parent.parent / "data"
data_dir.mkdir(exist_ok=True)

for name in FILES:
    target = data_dir / name
    if target.exists():
        print(f"{name}: already downloaded")
        continue
    print(f"{name}: downloading...", flush=True)
    with urlopen(BASE + name) as response:
        target.write_bytes(response.read())
    print(f"{name}: {target.stat().st_size / 1e6:.1f} MB saved to {target}")
