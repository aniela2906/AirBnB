"""
Filter the full OSM map features to the sampled listings (the ones whose photos we scraped).

Inputs  (relative to the project folder, i.e. airbnb-osm-features/):
    data/processed/listing_map_features.csv   all listings (output of build_map_features.py)
    data/raw/final_sample.csv                 the final annotation sample (needs an `id` column)

Output:
    data/processed/listing_map_features_sample.csv   same columns, only the sampled listings,
                                                     in the same order as final_sample.csv

The full file is NOT modified.

Run from the project folder:
    python src/filter_to_sample.py
    python src/filter_to_sample.py --sample path/to/final_sample.csv   # if the sample is elsewhere
"""
import argparse
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
FEATURES = ROOT / "data" / "processed" / "listing_map_features.csv"
SAMPLE_DEFAULT = ROOT / "data" / "raw" / "final_sample.csv"
OUT = ROOT / "data" / "processed" / "listing_map_features_sample.csv"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=Path, default=SAMPLE_DEFAULT,
                    help="CSV with the sampled listings (needs an `id` column)")
    args = ap.parse_args()

    # ids are ~19-digit integers: read as int64, never as float
    sample_ids = pd.read_csv(args.sample, usecols=["id"], dtype={"id": "int64"})
    feats = pd.read_csv(FEATURES, dtype={"id": "int64"})

    if sample_ids["id"].duplicated().any():
        raise ValueError("final_sample.csv contains duplicate ids")

    out = sample_ids.merge(feats, on="id", how="left", validate="one_to_one")

    missing = out[out.drop(columns="id").isna().any(axis=1)]
    if len(missing):
        raise ValueError(f"{len(missing)} sampled ids not found in {FEATURES.name}, "
                         f"e.g. {missing['id'].head(5).tolist()}. "
                         "Check that both files come from the same Inside Airbnb snapshot.")

    out.to_csv(OUT, index=False)
    print(f"Full features:   {len(feats)} listings")
    print(f"Sample:          {len(sample_ids)} listings")
    print(f"Wrote {len(out)} rows x {out.shape[1]} cols -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
