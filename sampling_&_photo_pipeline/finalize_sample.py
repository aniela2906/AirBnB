#!/usr/bin/env python3
"""
STEP 3 - Build the final sample of 450 listings that all have good photos, and write the
blind annotation sheets.

A listing is VALID if it was downloaded successfully (status ok / cover_only in the download
log) AND its folder holds at least MIN_PHOTOS photos (config.py). Every invalid listing of the
sample is replaced by the next unused VALID listing from the reserve of THE SAME host group; the
replacement inherits the slot of the listing it replaces (shared/individual role and annotator).
Therefore the final sample keeps exactly:
    150 per host group | 50 shared (17/17/16) | 100 individual listings per annotator
Reserve listings are downloaded on demand (in the configured PHOTO_MODE); the script repeats
"download -> check -> replace" until every slot is filled.

Everything is a deterministic function of: sample_listings.csv, sample_reserve.csv (draw order)
and download_log.csv. Commit the log together with final_sample_ids.csv to reproduce the exact
final sample (downloads depend on the network, so the log is part of the "data").

The photo folder is cleaned up at the end: airbnb_photos/ keeps ONLY the folders of the final 450
listings (nothing else); failed / replaced / unused listings are MOVED (not deleted) to
airbnb_photos_excluded/. With --package one zip per annotator is built (their 150 listings'
photos + their annotation sheet), so annotators never see the other listings.

Usage:  python finalize_sample.py [--package]
        (re-run safely at any time; it is idempotent)
"""
import argparse
import shutil
import zipfile

import pandas as pd

import config
from common import (count_photos, migrate_old_log, photo_folder, read_log, sha256_ids, tidy,
                    update_manifest)
from download_photos import _restore, run_download

MAX_ROUNDS = 10


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["cover", "all", "browser"], default=config.PHOTO_MODE)
    p.add_argument("--min-photos", type=int, default=config.MIN_PHOTOS)
    p.add_argument("--headed", action="store_true")
    p.add_argument("--package", action="store_true", help="also build one zip per annotator")
    args, _ = p.parse_known_args()
    return args


def state_of(lid, log, min_photos):
    status, _ = log.get(lid, ("", 0))
    if status == "":
        return "pending"                                  # never attempted
    if status in ("ok", "cover_only") and count_photos(photo_folder(lid)) >= min_photos:
        return "valid"
    return "invalid"                                      # failed or too few photos


def write_sheet(ids, path):
    """Blind sheet: id + empty label columns (no host group / availability info)."""
    sheet = pd.DataFrame({"id": [str(i) for i in ids], "label": "", "confidence": "", "notes": ""})
    sheet.to_excel(path, index=False)   # xlsx keeps the 19-digit ids as text (Excel mangles them in CSV)
    try:
        from openpyxl import load_workbook
        from openpyxl.worksheet.datavalidation import DataValidation
        wb = load_workbook(path)
        ws = wb.active
        last = len(ids) + 1
        dv_label = DataValidation(type="list", formula1='"' + ",".join(config.LABELS) + '"', allow_blank=True)
        dv_conf = DataValidation(type="list", formula1='"1,2,3"', allow_blank=True)   # 1 low .. 3 high
        ws.add_data_validation(dv_label)
        ws.add_data_validation(dv_conf)
        dv_label.add(f"B2:B{last}")
        dv_conf.add(f"C2:C{last}")
        ws.freeze_panes = "A2"
        for col, width in zip("ABCD", (24, 18, 12, 50)):
            ws.column_dimensions[col].width = width
        wb.save(path)
    except Exception:
        pass   # the plain sheet is fine without dropdowns


def organize_photo_folders(keep_ids):
    """airbnb_photos/ keeps ONLY the folders of `keep_ids`; everything else is moved to the
    excluded folder (reversible). Folders of kept listings are tidied (no leftovers)."""
    c = config
    keep = set(keep_ids)
    c.PHOTOS_DIR.mkdir(exist_ok=True)
    c.EXCLUDED_DIR.mkdir(exist_ok=True)
    back = out = 0
    for lid in keep:                                           # needed again -> move back
        src, dst = c.EXCLUDED_DIR / lid, c.PHOTOS_DIR / lid
        if src.is_dir():
            if dst.is_dir() and count_photos(dst) > 0:
                shutil.rmtree(src)                             # a newer copy already exists
            else:
                if dst.is_dir():
                    shutil.rmtree(dst)
                shutil.move(str(src), str(dst))
                back += 1
    for item in list(c.PHOTOS_DIR.iterdir()):                  # not needed -> move out
        if item.is_dir() and item.name in keep:
            continue
        dst = c.EXCLUDED_DIR / item.name
        if dst.exists():
            shutil.rmtree(dst) if dst.is_dir() else dst.unlink()
        shutil.move(str(item), str(dst))
        out += 1
    for lid in keep:                                           # tidy kept folders
        folder = c.PHOTOS_DIR / lid
        if (folder / "_old").exists():
            _restore(folder, folder / "_old")
        for f in folder.glob("*.part"):
            f.unlink()
    return back, out


def build_packages(final):
    """One zip per annotator: photos/<id>/*.jpg for their 150 listings + their sheet + a short README."""
    c = config
    c.PACKAGES_DIR.mkdir(exist_ok=True)
    readme = ("Annotation package\n\n"
              "- annotation_Ax.xlsx : your sheet; one row per listing, in the order you should work.\n"
              "- photos/<id>/      : the photos of that listing (the id is in the first column of the sheet).\n\n"
              "Fill in 'label' (" + ", ".join(c.LABELS) + "), optionally 'confidence' (1 = unsure ... 3 = sure) "
              "and 'notes'.\nLabel on your own and do not discuss the listings before everybody is done; "
              "the shared listings are used to measure agreement.\nDo not look up the listings online.\n")
    for k in range(1, c.N_ANNOTATORS + 1):
        sub = final[(final["role"] == "shared") | (final["annotator"] == f"A{k}")]
        zpath = c.PACKAGES_DIR / f"A{k}_package.zip"
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_STORED) as z:   # photos are already compressed
            z.write(c.ANNOTATION_DIR / f"annotation_A{k}.xlsx", f"annotation_A{k}.xlsx")
            z.writestr("README.txt", readme)
            for lid in sub["id"]:
                for f in sorted((c.PHOTOS_DIR / lid).iterdir()):
                    if f.is_file():
                        z.write(f, f"photos/{lid}/{f.name}")
        print(f"  {zpath.name}: {len(sub)} listings, {zpath.stat().st_size / 1e6:,.0f} MB")


def main():
    migrate_old_log()
    a = parse_args()
    c = config
    sample = pd.read_csv(c.SAMPLE_CSV, dtype=str, encoding="utf-8-sig", keep_default_na=False)
    reserve = pd.read_csv(c.RESERVE_CSV, dtype=str, encoding="utf-8-sig", keep_default_na=False)
    if "reserve_rank" not in reserve.columns:
        raise SystemExit("sample_reserve.csv has no reserve_rank: re-run sample_listings.py first.")
    reserve["reserve_rank"] = reserve["reserve_rank"].astype(int)
    reserve_by_group = {g: reserve[reserve["host_group"] == g].sort_values("reserve_rank").to_dict("records")
                        for g in c.GROUPS}

    # ---------------- download -> check -> replace until every slot is filled ----------------
    for rnd in range(1, MAX_ROUNDS + 1):
        log = read_log(c.DOWNLOAD_LOG)
        state = {lid: state_of(lid, log, a.min_photos) for lid in pd.concat([sample["id"], reserve["id"]])}
        to_download, plan = [], {}
        for g in c.GROUPS:
            bad = [i for i in sample.index[sample["host_group"] == g] if state[sample.at[i, "id"]] != "valid"]
            fill, pend = [], []
            for rec in reserve_by_group[g]:
                if len(fill) + len(pend) >= len(bad):
                    break
                if state[rec["id"]] == "valid":
                    fill.append(rec)
                elif state[rec["id"]] == "pending":
                    pend.append(rec)
            if len(fill) + len(pend) < len(bad):
                raise SystemExit(f"Reserve of group '{g}' is exhausted. Increase N_RESERVE_PER_GROUP in "
                                 "config.py, re-run sample_listings.py (same seed: the 450 stay identical) "
                                 "and run this script again.")
            plan[g] = (bad, fill)
            to_download += pend
        n_bad = sum(len(b) for b, _ in plan.values())
        print(f"\nRound {rnd}: {n_bad} sample listings invalid (failed / < {a.min_photos} photos); "
              f"{len(to_download)} reserve listings to download")
        if not to_download:
            break
        run_download(to_download, c.PHOTOS_DIR, a.mode, headed=a.headed)
    else:
        raise SystemExit("Did not converge; check download_log.csv.")

    # ---------------- build the final sample ----------------
    replaced = {}
    for g, (bad, fill) in plan.items():
        assert len(bad) == len(fill)
        replaced.update(dict(zip(bad, fill)))
    rows = []
    for i, row in sample.iterrows():
        if i in replaced:
            new = dict(replaced[i])
            new.update(role=row["role"], annotator=row["annotator"], replaces_id=row["id"])
        else:
            new = row.to_dict()
            new["replaces_id"] = ""
        rows.append(new)
    final = pd.DataFrame(rows)
    final["orig_row"] = final["orig_row"].astype(int)
    final = final.sort_values("orig_row").reset_index(drop=True)      # original CSV order
    moved_back, moved_out = organize_photo_folders(final["id"])
    final["n_photos"] = [count_photos(c.PHOTOS_DIR / lid) for lid in final["id"]]

    # ---------------- sanity checks ----------------
    problems = []
    if not final["id"].is_unique or len(final) != len(sample):
        problems.append("ids not unique or wrong number of rows")
    for col in ("host_group", "role", "annotator"):
        if not final[col].value_counts().sort_index().equals(sample[col].value_counts().sort_index()):
            problems.append(f"{col} counts changed")
    if (final["n_photos"] < a.min_photos).any():
        problems.append("a listing has too few photos")
    if problems:
        raise SystemExit("Sanity check failed: " + "; ".join(problems))

    # ---------------- write outputs ----------------
    tidy(final).to_csv(c.FINAL_SAMPLE_CSV, index=False, encoding="utf-8-sig")
    slim_cols = ["id", "listing_url", "host_group", "role", "annotator", "n_photos", "replaces_id"]
    final[[col for col in slim_cols if col in final.columns]].to_csv(c.FINAL_IDS_CSV, index=False)
    c.ANNOTATION_DIR.mkdir(exist_ok=True)
    for k in range(1, c.N_ANNOTATORS + 1):
        sub = final[(final["role"] == "shared") | (final["annotator"] == f"A{k}")]
        write_sheet(sub["id"].tolist(), c.ANNOTATION_DIR / f"annotation_A{k}.xlsx")

    if a.package:
        print("\nBuilding annotator packages ...")
        build_packages(final)

    update_manifest("finalize", {
        "photo_mode": a.mode, "min_photos": a.min_photos, "n_replaced": len(replaced),
        "replaced_per_group": {g: len(b) for g, (b, _) in plan.items()},
        "final_ids_sha256": sha256_ids(final["id"]),
    })

    # ---------------- summary ----------------
    print(f"\nFinal sample: {len(final)} listings -> {c.FINAL_SAMPLE_CSV}")
    print(f"Slim id list (commit this one): {c.FINAL_IDS_CSV}")
    print(f"Annotation sheets: {c.ANNOTATION_DIR}  (existing sheets were overwritten)")
    print(f"Photo folder {c.PHOTOS_DIR}: {len(final)} listings only ({moved_out} other items moved to "
          f"{c.EXCLUDED_DIR.name}, {moved_back} moved back)")
    print(f"Replaced {len(replaced)} listings; per group:", {g: len(b) for g, (b, _) in plan.items()})
    print("\nGroup x role:\n", pd.crosstab(final["host_group"], final["role"]).reindex(c.GROUPS))
    print("\nListings per annotator (own + shared):")
    for k in range(1, c.N_ANNOTATORS + 1):
        print(f"  A{k}: {((final['annotator'] == f'A{k}') | (final['role'] == 'shared')).sum()}")
    print("\nGroup x room_type:\n", pd.crosstab(final["host_group"], final["room_type"]).reindex(c.GROUPS))
    print("\nUnique hosts per group:\n", final.groupby("host_group")["host_id"].nunique().reindex(c.GROUPS))
    print(f"\nPhotos per listing: min {final['n_photos'].min()}, median {final['n_photos'].median():.0f}, "
          f"max {final['n_photos'].max()}")


if __name__ == "__main__":
    main()
