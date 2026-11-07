#!/usr/bin/env python3
"""
STEP 1 - Create the datasets
============================
 
Reads the four RECODED annotator files (labels: lived_in, commercial, ambiguous_evidence,
insufficient_evidence; created by recode_hybrid_labels.py) and final_sample_ids.csv, validates
them, and writes three files:

    merged_annotations.csv    one row per annotation (600 rows): all annotators' votes, confidence and notes
    consensus_shared_50.csv   the 50 pictures labelled by all four annotators: each annotator's label and
                              confidence, plus the consensus label (this is the input of step 2, the agreement)
    final_dataset_450.csv     one row per picture (450): the label to analyse, plus host group and a
                              hotel/hostel flag (this is the main input of step 3, the exploratory analysis)

Consensus rule for the shared pictures: the label with strictly the most votes wins; with no winner
(2-2 tie or 1-1-1-1 split) the label is left empty and the picture is excluded from label-based analyses.

Usage
-----
    python create_datasets.py

All paths default to the folder this script is in, so it can be run from anywhere:
        --data-dir          folder with final_sample_ids.csv (default: this script's folder)
        --annotations-dir   folder with the four annotator .xlsx files (default: annotations+guide)
        --out-dir           folder for the three CSV files (default: datasets)
Relative paths given on the command line are read from the folder the terminal is in.

Requires: pandas, numpy, openpyxl  (+ annotation_common.py in the same folder)
"""

import argparse
import re
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from annotation_common import (CONF_LEVELS, CSV_SEP, EVIDENCE_CONFIDENCE, EVIDENCE_LABELS, LABELS, check,
                               section)

# =============================================================================
# CONFIG
# =============================================================================
ANNOTATION_FILES = {
    "A1": "annotation_A1.xlsx",
    "A2": "annotation_A2.xlsx",
    "A3": "annotation_A3.xlsx",
    "A4": "annotation_A4.xlsx",
}
SHARED_IDS_FILE = "final_sample_ids.csv"

# Default locations, relative to the folder this script is in
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_ANNOTATIONS_DIR = SCRIPT_DIR / "annotations+guide"
DEFAULT_OUT_DIR = SCRIPT_DIR / "datasets"

# Pictures without a single winning label (2-2 tie or 4-way split) are left out of the analysis.
# To resolve one by hand, add it here, e.g. {"43846413": "lived_in"}, and rerun.
ADJUDICATED_LABELS = {}


# =============================================================================
# 1. LOAD & VALIDATE
# =============================================================================
def normalise_note(note):
    """'ambiguous _evidence ' -> 'ambiguous_evidence' (all whitespace removed, lower case)."""
    return np.nan if pd.isna(note) else re.sub(r"\s+", "", str(note)).lower()


def categorize_note(note):
    """
    What does the note add BEYOND the label?
      hotel_hostel_tag = the note is just 'hotel', 'hostel' or 'hotel / hostel'
      free_text        = any other written comment
      none             = no note, or only the standard 'ambiguous_evidence' / 'insufficient_evidence'
                         note, which just repeats the label
    """
    if pd.isna(note):
        return "none"
    if normalise_note(note) in EVIDENCE_LABELS:
        return "none"
    t = re.sub(r"\s+", " ", str(note).strip().lower())
    if re.fullmatch(r"(hotel|hostel)( ?/ ?(hotel|hostel))?", t):
        return "hotel_hostel_tag"
    return "free_text"


def load_data(data_dir, annotations_dir):
    section("1. LOAD & VALIDATE")

    # ---- shared-ID file --------------------------------------------------------
    # The 'id' column of this file was damaged by Excel (large IDs became things like
    # 5,00569E+17), but listing_url contains the full ID, so we rebuild the ID from it.
    shared = pd.read_csv(data_dir / SHARED_IDS_FILE, sep=None, engine="python", dtype=str)
    shared.columns = [c.strip() for c in shared.columns]
    shared["id_from_url"] = shared["listing_url"].str.extract(r"rooms/(\d+)")[0]
    check(shared["id_from_url"].notna().all(), "every listing_url contains an ID")
    intact = shared["id"].str.fullmatch(r"\d+")
    check((shared.loc[intact, "id"] == shared.loc[intact, "id_from_url"]).all(),
          f"intact IDs in the CSV match their URLs ({(~intact).sum()} damaged IDs were rebuilt from the URL)")
    shared["id"] = shared["id_from_url"]
    shared = shared.drop(columns="id_from_url")
    check(shared["id"].is_unique, f"{len(shared)} unique pictures in the sample file")
    shared["is_shared"] = shared["annotator"].str.strip().str.lower().eq("all")
    check(shared["is_shared"].sum() == 50, "50 pictures are marked as annotated by all annotators")

    # ---- annotator files -------------------------------------------------------
    missing = [fname for fname in ANNOTATION_FILES.values() if not (annotations_dir / fname).exists()]
    if missing:
        raise FileNotFoundError(f"Could not find {', '.join(missing)} in {annotations_dir}. "
                                f"Point the script to the right folder with --annotations-dir.")
    frames = []
    for annotator, fname in ANNOTATION_FILES.items():
        df = pd.read_excel(annotations_dir / fname, dtype={"id": str})
        df.columns = [c.strip().lower() for c in df.columns]
        check(list(df.columns) == ["id", "label", "confidence", "notes"],
              f"{fname}: columns are id, label, confidence, notes")
        df["id"] = df["id"].str.strip()
        check(df["id"].str.fullmatch(r"\d+").all(), f"{annotator}: all IDs are plain digit strings")
        df["label"] = df["label"].astype(str).str.strip().str.lower()
        df["notes"] = df["notes"].astype("object").map(
            lambda x: np.nan if pd.isna(x) or str(x).strip() == "" else str(x).strip())
        df.insert(1, "annotator", annotator)
        check(df["id"].is_unique, f"{annotator}: no duplicate IDs ({len(df)} rows)")
        check(df["label"].isin(LABELS).all(), f"{annotator}: only the 4 allowed labels")
        check(df["confidence"].isin(CONF_LEVELS).all(), f"{annotator}: confidence is always 1, 2 or 3")
        ev = df["label"].isin(EVIDENCE_LABELS)
        norm = df["notes"].map(normalise_note)
        check((df.loc[ev, "confidence"] == EVIDENCE_CONFIDENCE).all(),
              f"{annotator}: ambiguous_evidence / insufficient_evidence rows all have confidence {EVIDENCE_CONFIDENCE}")
        check((norm[ev] == df.loc[ev, "label"]).all() and not norm[~ev].isin(EVIDENCE_LABELS).any(),
              f"{annotator}: evidence labels agree with the notes in both directions")
        frames.append(df)
    merged = pd.concat(frames, ignore_index=True)

    # ---- cross-file consistency ------------------------------------------------
    check(len(merged) == 600, "600 annotations in total (4 x 150)")
    check(merged["id"].nunique() == 450, "450 unique pictures")
    check(set(merged["id"]) == set(shared["id"]), "annotated pictures == pictures in the sample file")
    shared_ids = set(shared.loc[shared["is_shared"], "id"])
    per_id = merged[merged["id"].isin(shared_ids)].groupby("id")["annotator"].nunique()
    check((per_id == 4).all() and len(per_id) == 50, "the 50 shared pictures appear in all 4 annotator files")
    singles = shared[~shared["is_shared"]].set_index("id")["annotator"]
    found_in = merged[~merged["id"].isin(shared_ids)].set_index("id")["annotator"]
    check((found_in == singles.reindex(found_in.index)).all(),
          "each of the 400 other pictures sits in the file of the annotator the sample file assigns it to")
    check(merged.groupby("annotator").size().eq(150).all(), "150 rows per annotator")

    # ---- enrich ----------------------------------------------------------------
    meta = shared[["id", "listing_url", "host_group", "is_shared"]]
    merged = merged.merge(meta, on="id", how="left", validate="many_to_one")
    merged["note_category"] = merged["notes"].map(categorize_note)
    merged = merged.sort_values(["id", "annotator"], key=lambda s: s.map(int).astype("object") if s.name == "id" else s)
    merged = merged[["id", "annotator", "label", "confidence", "notes", "note_category",
                     "host_group", "is_shared", "listing_url"]].reset_index(drop=True)
    print("\n  Label counts (600 annotations):", merged["label"].value_counts().reindex(LABELS).to_dict())
    return merged, shared


def shared_wide(merged):
    """The 50 shared pictures as two tables (pictures x annotators): labels and confidences."""
    sh = merged[merged["is_shared"]]
    return (sh.pivot(index="id", columns="annotator", values="label"),
            sh.pivot(index="id", columns="annotator", values="confidence"))


# =============================================================================
# 2. CONSENSUS LABELS FOR THE 50 SHARED PICTURES + FINAL DATASET
# =============================================================================
def build_consensus(merged, L, C):
    """
    Decision rule (all 4 annotators saw each picture):
      1. One label has strictly the most votes -> it wins.
           rule = unanimous (4-0) / majority_3of4 (3-1) / plurality_2of4 (2-1-1)
      2. Otherwise (2-2 tie or 1-1-1-1 split) there is no winner -> label left EMPTY.
           rule = unresolved_tie   (or `adjudicated` if you entered a label in ADJUDICATED_LABELS)
    Confidence is NOT used to break ties: the two evidence labels always have confidence 3, so
    confidence totals cannot separate them from the other labels in a fair way.
    Final confidence = mean confidence of the annotators who voted for the final label.
    """
    section("3. CONSENSUS LABELS (shared pictures)")
    meta = merged[merged["is_shared"]].drop_duplicates("id").set_index("id")[["host_group", "listing_url"]]
    bad = {k: v for k, v in ADJUDICATED_LABELS.items() if k not in L.index or v not in LABELS}
    check(not bad, "ADJUDICATED_LABELS only contains shared picture ids and valid labels")
    annotators = list(L.columns)
    out = []
    for pic in L.index:
        labs, confs = L.loc[pic], C.loc[pic]
        votes = Counter(labs)
        top = max(votes.values())
        leaders = [c for c in LABELS if votes.get(c, 0) == top]
        if len(leaders) == 1:
            final = leaders[0]
            rule = {4: "unanimous", 3: "majority_3of4", 2: "plurality_2of4"}[top]
        elif pic in ADJUDICATED_LABELS:
            final, rule = ADJUDICATED_LABELS[pic], "adjudicated"
        else:
            final, rule = np.nan, "unresolved_tie"
        resolved = isinstance(final, str)
        backers = confs[labs == final] if resolved else confs[:0]
        n_for = len(backers)
        rec = {"id": pic, "listing_url": meta.loc[pic, "listing_url"], "host_group": meta.loc[pic, "host_group"]}
        for an in annotators:
            rec[f"{an}_label"] = labs[an]
        for an in annotators:
            rec[f"{an}_confidence"] = confs[an]
        rec.update({
            "vote_pattern": "-".join(str(v) for v in sorted(votes.values(), reverse=True)),
            "label_final": final,
            "confidence_final": backers.mean() if n_for else np.nan,
            "n_votes_for_final": n_for if resolved else np.nan,
            "agreement_share": n_for / len(annotators) if resolved else np.nan,
            "decision_rule": rule,
        })
        out.append(rec)
    cons = pd.DataFrame(out).sort_values("id", key=lambda s: s.map(int).astype("object")).reset_index(drop=True)
    cons["n_votes_for_final"] = cons["n_votes_for_final"].astype("Int64")

    print("  Vote patterns (4 = unanimous):")
    print(cons["vote_pattern"].value_counts().to_string())
    print("\n  How the final label was decided:")
    print(cons["decision_rule"].value_counts().to_string())
    print("\n  Final label distribution of the 50 shared pictures:")
    dist = cons["label_final"].value_counts().reindex(LABELS).fillna(0).astype(int)
    dist["(no winner - left out)"] = int(cons["label_final"].isna().sum())
    print(dist.to_string())
    n_low = int((cons["agreement_share"] <= 0.5).sum())
    print(f"\n  Pictures whose final label is backed by only 2 of the 4 annotators: {n_low}")
    unres = cons[cons["label_final"].isna()]
    if len(unres):
        print(f"\n  {len(unres)} pictures have no winning label and are LEFT OUT of all label-based analyses:")
        for _, r in unres.iterrows():
            votes = ", ".join(f"{an}={r[f'{an}_label']}" for an in annotators)
            print(f"    {r['id']}  ({votes})")
        print("  -> to resolve one by hand, add it to ADJUDICATED_LABELS at the top of the script and rerun.")
    return cons


def build_final_dataset(merged, cons):
    """
    One row per picture (450). Columns:
      id, listing_url, host_group   identification / grouping variable
      source                        'single_annotator' (400 pictures) or 'consensus_of_4' (the 50 shared ones)
      label_final                   the label to analyse (the annotator's label, or the consensus label);
                                    EMPTY for shared pictures without a winning label
      confidence_final              the annotator's confidence, or the mean confidence of the annotators who
                                    voted for the consensus label (always 3 for the two evidence labels)
      decision_rule                 how label_final was decided (see build_consensus); 'single_annotator' for the 400
      n_votes_for_final             shared pictures only: how many of the 4 annotators voted for label_final
      agreement_share               shared pictures only: n_votes_for_final / 4  (0.5, 0.75 or 1.0)
      hotel_hostel_tag              True if any annotator's note for the picture is the tag 'hotel', 'hostel'
                                    or 'hotel / hostel' (note_category == 'hotel_hostel_tag' in merged_annotations)
    The free-text notes and the per-annotator details stay in merged_annotations.csv / consensus_shared_50.csv.
    """
    section("4. FINAL 450-PICTURE DATASET")
    singles = merged[~merged["is_shared"]].copy()
    hotel_ids = set(merged.loc[merged["note_category"] == "hotel_hostel_tag", "id"])
    singles_out = pd.DataFrame({
        "id": singles["id"], "listing_url": singles["listing_url"], "host_group": singles["host_group"],
        "source": "single_annotator",
        "label_final": singles["label"], "confidence_final": singles["confidence"].astype(float),
        "decision_rule": "single_annotator",
        "n_votes_for_final": pd.array([pd.NA] * len(singles), dtype="Int64"),
        "agreement_share": np.nan,
        "hotel_hostel_tag": singles["id"].isin(hotel_ids),
    })
    cons_out = pd.DataFrame({
        "id": cons["id"], "listing_url": cons["listing_url"], "host_group": cons["host_group"],
        "source": "consensus_of_4",
        "label_final": cons["label_final"], "confidence_final": cons["confidence_final"],
        "decision_rule": cons["decision_rule"],
        "n_votes_for_final": cons["n_votes_for_final"].astype("Int64"),
        "agreement_share": cons["agreement_share"],
        "hotel_hostel_tag": cons["id"].isin(hotel_ids),
    })
    final = pd.concat([singles_out, cons_out], ignore_index=True)
    final = final.sort_values("id", key=lambda s: s.map(int).astype("object")).reset_index(drop=True)
    check(len(final) == 450 and final["id"].is_unique, "final dataset: 450 unique pictures")
    n_lab = int(final["label_final"].notna().sum())
    check(450 - n_lab == int(cons["label_final"].isna().sum()), f"{n_lab} pictures have a final label; the rest are shared pictures without a winner")
    print("  Final label distribution (pictures with a label):")
    print(final["label_final"].value_counts().reindex(LABELS).to_string())
    return final


# =============================================================================
# MAIN
# =============================================================================
def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-dir", default=SCRIPT_DIR,
                        help="folder with final_sample_ids.csv (default: this script's folder)")
    parser.add_argument("--annotations-dir", default=DEFAULT_ANNOTATIONS_DIR,
                        help="folder with the four annotator .xlsx files (default: annotations+guide)")
    parser.add_argument("--out-dir", default=DEFAULT_OUT_DIR,
                        help="folder for the three CSV files (default: datasets)")
    args = parser.parse_args()

    data_dir = Path(args.data_dir)
    annotations_dir = Path(args.annotations_dir)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 30)

    merged, _ = load_data(data_dir, annotations_dir)
    merged.to_csv(out_dir / "merged_annotations.csv", sep=CSV_SEP, index=False)
    print(f"\n  -> saved {out_dir / 'merged_annotations.csv'} ({len(merged)} rows)")

    L, C = shared_wide(merged)
    cons = build_consensus(merged, L, C)
    cons.to_csv(out_dir / "consensus_shared_50.csv", sep=CSV_SEP, index=False)
    final = build_final_dataset(merged, cons)
    final.to_csv(out_dir / "final_dataset_450.csv", sep=CSV_SEP, index=False)

    section("DONE - step 1")
    print(f"  Created in {out_dir}:")
    print("    merged_annotations.csv    (600 rows)")
    print("    consensus_shared_50.csv   (50 rows)   -> input of annotator_agreement.ipynb")
    print("    final_dataset_450.csv     (450 rows)  -> input of exploratory_analysis.ipynb")
    print("\n  Reminder: IDs are up to 19 digits long. Excel silently rounds numbers beyond 15 digits, so when you\n"
          "  open the CSVs in Excel import the 'id' column as TEXT (Data > From Text/CSV), or just read them with\n"
          "  pandas (dtype={'id': str}). The listing_url column always carries the exact ID.")


if __name__ == "__main__":
    main()
