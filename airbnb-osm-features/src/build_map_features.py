"""
Build OpenStreetMap-based surroundings features for every Inside Airbnb
Copenhagen listing.

Features (one row per listing id):
    n_food_drink_500m          restaurants, cafes, bars and pubs within RADIUS_M
    n_attraction_500m          tourist attractions/museums/etc. within RADIUS_M
    dist_nearest_attraction_m  metres to the nearest attraction
    dist_nearest_station_m     metres to the nearest rail station (metro, S-tog, regional, intercity)
    dist_nearest_metro_station_m  metres to the nearest metro station only

Pipeline
    1. Read data/raw/listings_detailed.csv (Inside Airbnb, detailed file).
    2. Download POIs from OpenStreetMap ONCE for the whole listing area and
       cache them in data/raw/osm_pois.gpkg (+ metadata json with retrieval date).
    3. Compute the features locally for every listing.
    4. Write data/processed/listing_map_features.csv.

Run from the repository root:
    python src/build_map_features.py            # uses cached POIs if present
    python src/build_map_features.py --refresh  # re-download POIs from OSM
"""
import argparse
import datetime as dt
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from shapely.geometry import box

# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[1]
LISTINGS_PATH = ROOT / "data" / "raw" / "listings_detailed.csv"
POI_CACHE = ROOT / "data" / "raw" / "osm_pois.gpkg"
POI_META = ROOT / "data" / "raw" / "osm_pois_meta.json"
OUT_PATH = ROOT / "data" / "processed" / "listing_map_features.csv"

METRIC_CRS = "EPSG:25832"  # ETRS89 / UTM 32N: metres, the standard CRS for Denmark
RADIUS_M = 500             # single radius used for all counts
BUFFER_M = 2000            # download area = listing bounding box + this margin

# Optional: pin OSM to a date for stricter reproducibility, e.g. "2026-10-24T00:00:00Z"
# (works on the public overpass-api.de instance). None = current data; the cached
# POI file committed to the repo then fixes the data for everyone.
OSM_SNAPSHOT_DATE = None

# Raw OSM tags to download (key -> accepted values)
OSM_TAGS = {
    "amenity": ["restaurant", "cafe", "bar", "pub"],
    "tourism": ["attraction", "museum", "gallery", "zoo", "aquarium", "theme_park"],
    "railway": ["station", "halt"],  # metro, S-tog, regional and intercity stations
}


# --------------------------------------------------------------------------
# Listings
# --------------------------------------------------------------------------
def load_listings(path: Path) -> gpd.GeoDataFrame:
    df = pd.read_csv(path, usecols=["id", "latitude", "longitude"])
    n_all = len(df)
    df = df.dropna(subset=["latitude", "longitude"]).drop_duplicates("id")
    print(f"Listings: {len(df)} usable of {n_all} rows")
    gdf = gpd.GeoDataFrame(
        df[["id"]], geometry=gpd.points_from_xy(df["longitude"], df["latitude"]), crs="EPSG:4326"
    )
    return gdf.to_crs(METRIC_CRS).reset_index(drop=True)


# --------------------------------------------------------------------------
# OSM download + classification
# --------------------------------------------------------------------------
def classify(gdf: gpd.GeoDataFrame) -> pd.Series:
    """Map raw OSM tags to our analysis categories."""
    def col(name):
        return gdf[name] if name in gdf.columns else pd.Series(pd.NA, index=gdf.index)

    amenity, tourism, railway = col("amenity"), col("tourism"), col("railway")

    cat = pd.Series(pd.NA, index=gdf.index, dtype="object")
    cat[amenity.isin(OSM_TAGS["amenity"])] = "food_drink"
    cat[tourism.isin(OSM_TAGS["tourism"])] = "attraction"
    cat[railway.isin(OSM_TAGS["railway"])] = "station"
    return cat


def is_metro(gdf: gpd.GeoDataFrame) -> pd.Series:
    """True for rail stations that are metro (OSM: station=subway or subway=yes)."""
    def col(name):
        return gdf[name] if name in gdf.columns else pd.Series(pd.NA, index=gdf.index)

    on_rail = col("railway").isin(OSM_TAGS["railway"])
    return (on_rail & ((col("station") == "subway") | (col("subway") == "yes"))).astype(bool)


def fetch_pois(listings: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    import osmnx as ox  # imported here so the script runs from cache without osmnx

    minx, miny, maxx, maxy = listings.total_bounds
    area = box(minx - BUFFER_M, miny - BUFFER_M, maxx + BUFFER_M, maxy + BUFFER_M)
    west, south, east, north = gpd.GeoSeries([area], crs=METRIC_CRS).to_crs(4326).total_bounds

    ox.settings.timeout = 600
    if OSM_SNAPSHOT_DATE:
        ox.settings.overpass_settings = (
            '[out:json][timeout:{timeout}][date:"%s"]{maxsize}' % OSM_SNAPSHOT_DATE
        )

    parts = []
    for key, values in OSM_TAGS.items():  # one query per key keeps Overpass requests small
        print(f"Downloading OSM {key}={values} ...")
        parts.append(ox.features_from_bbox(bbox=(west, south, east, north), tags={key: values}))
    raw = pd.concat(parts).reset_index()

    id_cols = list(raw.columns[:2])  # (element type, osm id); names differ by osmnx version
    raw = raw.drop_duplicates(subset=id_cols)
    raw = gpd.GeoDataFrame(raw, geometry="geometry", crs="EPSG:4326").to_crs(METRIC_CRS)
    raw["category"] = classify(raw)
    raw["is_metro"] = is_metro(raw)
    raw = raw.dropna(subset=["category"])
    raw["geometry"] = raw.geometry.centroid  # buildings/areas -> single point

    pois = gpd.GeoDataFrame(raw[id_cols + ["name", "category", "is_metro", "geometry"]],
                            geometry="geometry", crs=METRIC_CRS)
    pois = pois.rename(columns={id_cols[0]: "osm_element", id_cols[1]: "osm_id"})

    POI_CACHE.parent.mkdir(parents=True, exist_ok=True)
    pois.to_file(POI_CACHE, driver="GPKG")
    POI_META.write_text(json.dumps({
        "retrieved_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "osm_snapshot_date": OSM_SNAPSHOT_DATE,
        "osmnx_version": ox.__version__,
        "tags": OSM_TAGS,
        "bbox_wgs84": [west, south, east, north],
        "n_pois": int(len(pois)),
    }, indent=2))
    return pois


def load_pois(listings: gpd.GeoDataFrame, refresh: bool) -> gpd.GeoDataFrame:
    if POI_CACHE.exists() and not refresh:
        print(f"Using cached POIs: {POI_CACHE.relative_to(ROOT)}")
        return gpd.read_file(POI_CACHE).to_crs(METRIC_CRS)
    return fetch_pois(listings)


# --------------------------------------------------------------------------
# Features
# --------------------------------------------------------------------------
def build_features(listings: gpd.GeoDataFrame, pois: gpd.GeoDataFrame) -> pd.DataFrame:
    xy = np.c_[listings.geometry.x, listings.geometry.y]
    out = listings[["id"]].copy()

    trees = {}
    for cat in ("food_drink", "attraction", "station"):
        sub = pois[pois["category"] == cat]
        print(f"  {cat:12s} {len(sub):6d} POIs")
        if sub.empty:
            raise RuntimeError(f"No OSM POIs found for category '{cat}'. "
                               "Check the download (try --refresh) before continuing.")
        trees[cat] = cKDTree(np.c_[sub.geometry.x, sub.geometry.y])

    out[f"n_food_drink_{RADIUS_M}m"] = trees["food_drink"].query_ball_point(xy, RADIUS_M, return_length=True)
    out[f"n_attraction_{RADIUS_M}m"] = trees["attraction"].query_ball_point(xy, RADIUS_M, return_length=True)
    out["dist_nearest_attraction_m"] = trees["attraction"].query(xy)[0].round(1)
    out["dist_nearest_station_m"] = trees["station"].query(xy)[0].round(1)

    metro = pois[(pois["category"] == "station") & pois["is_metro"].astype(bool)]
    print(f"  {'metro':12s} {len(metro):6d} POIs (subset of station)")
    if metro.empty:
        raise RuntimeError("No metro stations found (OSM station=subway / subway=yes). "
                           "Check the download or the tags before continuing.")
    if len(metro) < 20:  # Copenhagen Metro has ~40+ stations
        print("  WARNING: fewer than 20 metro stations found; check OSM tagging.")
    metro_tree = cKDTree(np.c_[metro.geometry.x, metro.geometry.y])
    out["dist_nearest_metro_station_m"] = metro_tree.query(xy)[0].round(1)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true", help="re-download POIs from OSM")
    args = ap.parse_args()

    listings = load_listings(LISTINGS_PATH)
    pois = load_pois(listings, args.refresh)
    print("Computing features ...")
    features = build_features(listings, pois)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    features.to_csv(OUT_PATH, index=False)
    print(f"Wrote {len(features)} rows x {features.shape[1]} cols -> {OUT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
