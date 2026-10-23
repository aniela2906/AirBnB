#!/usr/bin/env python3
"""
STEP 1 - Stratified random sample of Copenhagen Airbnb listings for manual annotation.

Groups (calculated_host_listings_count):  single (1) | 2-5 | 6+ (more than 5)

Design
- 150 listings per group = 450. 50 are "shared" (labelled by all annotators; split 17/17/16),
  400 are "individual" (exactly 100 per annotator, balanced over the groups).
- Eligible = no missing values in the columns the analysis needs (see config.py) and a photo URL.
- At most MAX_PER_HOST listings per host, so a few big hosts cannot dominate a group.
- Per group a RESERVE list is drawn too (in draw order), used by finalize_sample.py to replace
  listings whose photos cannot be downloaded.
- Output keeps the ORIGINAL row order of the input CSV (not sorted by group).
- Fully deterministic: same input file + same config + same library versions = same sample.

Usage:  python sample_listings.py
"""
import numpy as np
import pandas as pd

import config
from common import sha256_file, sha256_ids, tidy, update_manifest


def draw_candidates(pool, n_main, n_total, max_per_host, seed, label):
    """Random order of listings with at most `cap` per host. Returns (rows, cap)."""
    shuffled = pool.sample(frac=1, random_state=seed)
    cap = max_per_host
    biggest = shuffled.groupby("host_id").size().max()
    while True:
        capped = shuffled.groupby("host_id").head(cap)   # keeps the shuffled order
        if len(capped) >= n_main or cap >= biggest:
            break
        cap += 1
    if cap != max_per_host:
        print(f"  [{label}] WARNING: too few hosts for cap={max_per_host}; raised cap to {cap}")
    if len(capped) < n_main:
        raise SystemExit(f"Group {label}: only {len(capped)} eligible listings, need {n_main}.")
    if len(capped) < n_total:
        print(f"  [{label}] note: only {len(capped) - n_main} reserve listings available")
    return capped.iloc[:n_total], cap


def main():
    c = config
    c.DATA_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(c.LISTINGS_CSV, dtype={"id": str, "host_id": str, "host_profile_id": str},
                     encoding="utf-8-sig", low_memory=False)
    df["orig_row"] = np.arange(len(df))                  # remember original CSV order
    print(f"Loaded {len(df):,} listings from {c.LISTINGS_CSV}")

    # The detailed file has an empty `neighbourhood`; the real one is neighbourhood_cleansed.
    if "neighbourhood_cleansed" in df.columns and df["neighbourhood_cleansed"].notna().any():
        df["neighbourhood"] = df["neighbourhood_cleansed"]
    required = list(c.REQUIRED_COLS) + ["neighbourhood", "picture_url"]
    missing_cols = [col for col in required if col not in df.columns]
    if missing_cols:
        raise SystemExit(f"Missing columns in input: {missing_cols}. Use Inside Airbnb's DETAILED "
                         "listings file (it contains picture_url and listing_url).")

    # --- eligibility -----------------------------------------------------------
    for col in c.NUMERIC_COLS:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.replace({"": np.nan}).drop_duplicates("id")
    n0 = len(df)
    df = df.dropna(subset=required)
    print(f"Dropped {n0 - len(df):,} listings with missing values in {required}")
    if c.ROOM_TYPES:
        df = df[df["room_type"].isin(c.ROOM_TYPES)]
        print(f"Restricted to room types {c.ROOM_TYPES}: {len(df):,} left")

    df["host_group"] = pd.cut(df["calculated_host_listings_count"], bins=[0, 1, 5, np.inf],
                              labels=c.GROUPS).astype(object)
    df = df.dropna(subset=["host_group"])
    pool_stats = (df.groupby("host_group").agg(listings=("id", "size"), hosts=("host_id", "nunique"))
                    .reindex(c.GROUPS))
    print("\nEligible pool:\n", pool_stats.to_string())

    # --- draw per group --------------------------------------------------------
    shared_counts = [c.N_SHARED_TOTAL // 3 + (1 if i < c.N_SHARED_TOTAL % 3 else 0) for i in range(3)]
    main_parts, reserve_parts, caps = [], [], {}
    print("\nDrawing sample:")
    for i, g in enumerate(c.GROUPS):
        pool = df[df["host_group"] == g]
        picked, cap = draw_candidates(pool, c.N_PER_GROUP, c.N_PER_GROUP + c.N_RESERVE_PER_GROUP,
                                      c.MAX_PER_HOST, c.SEED + i, g)
        caps[g] = int(cap)
        m = picked.iloc[:c.N_PER_GROUP].copy()
        r = picked.iloc[c.N_PER_GROUP:].copy()
        m["role"] = ["shared"] * shared_counts[i] + ["individual"] * (c.N_PER_GROUP - shared_counts[i])
        r["reserve_rank"] = np.arange(1, len(r) + 1)     # draw order = replacement order
        main_parts.append(m)
        reserve_parts.append(r)

    sample, reserve = pd.concat(main_parts), pd.concat(reserve_parts)

    # --- individual listings -> annotators (round robin, groups stay balanced) --
    ind = sample["role"] == "individual"
    sample["annotator"] = "all"
    sample.loc[ind, "annotator"] = [f"A{k % c.N_ANNOTATORS + 1}" for k in range(ind.sum())]

    sample = sample.sort_values("orig_row").reset_index(drop=True)   # original CSV order
    reserve = reserve.reset_index(drop=True)

    # --- reproducibility check against a previous run --------------------------
    if c.SAMPLE_CSV.exists():
        old = set(pd.read_csv(c.SAMPLE_CSV, usecols=["id"], dtype=str)["id"])
        if old == set(sample["id"]):
            print("\nCHECK: identical to the existing sample_listings.csv (reproduced exactly).")
        else:
            print("\n" + "!" * 70 + "\nWARNING: this sample DIFFERS from the existing sample_listings.csv "
                  "(different input file, config or library versions). Overwriting it.\n" + "!" * 70)

    tidy(sample).to_csv(c.SAMPLE_CSV, index=False, encoding="utf-8-sig")
    tidy(reserve).to_csv(c.RESERVE_CSV, index=False, encoding="utf-8-sig")

    update_manifest("sampling", {
        "input_file": c.LISTINGS_CSV.name, "input_sha256": sha256_file(c.LISTINGS_CSV),
        "seed": c.SEED, "n_per_group": c.N_PER_GROUP, "n_shared_total": c.N_SHARED_TOTAL,
        "n_annotators": c.N_ANNOTATORS, "n_reserve_per_group": c.N_RESERVE_PER_GROUP,
        "max_per_host_requested": c.MAX_PER_HOST, "max_per_host_used": caps,
        "room_types": c.ROOM_TYPES, "eligible_pool": pool_stats.to_dict("index"),
        "sample_ids_sha256": sha256_ids(sample["id"]),
    })

    # --- summary ---------------------------------------------------------------
    print(f"\nSaved {len(sample)} sampled listings -> {c.SAMPLE_CSV}")
    print(f"Saved {len(reserve)} reserve listings -> {c.RESERVE_CSV}")
    print("\nGroup x role:\n", pd.crosstab(sample["host_group"], sample["role"]).reindex(c.GROUPS))
    print("\nListings per annotator (own + shared):")
    for k in range(1, c.N_ANNOTATORS + 1):
        print(f"  A{k}: {((sample['annotator'] == f'A{k}') | (sample['role'] == 'shared')).sum()}")
    print("\nGroup x room_type:\n", pd.crosstab(sample["host_group"], sample["room_type"]).reindex(c.GROUPS))
    print("\nUnique hosts per group:\n", sample.groupby("host_group")["host_id"].nunique().reindex(c.GROUPS))


if __name__ == "__main__":
    main()
