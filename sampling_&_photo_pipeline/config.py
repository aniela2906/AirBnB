r"""
Central configuration: every script imports its settings from here, so changing a
setting in ONE place is enough and all steps stay consistent.

The data folder can be overridden without editing this file:
    Windows (cmd):   set AIRBNB_DATA_DIR=E:\other_folder
    Windows (PS):    $env:AIRBNB_DATA_DIR = "E:\other_folder"
    Linux / macOS:   export AIRBNB_DATA_DIR=/path/to/folder
"""
import os
from pathlib import Path

# ----------------------------- paths -----------------------------------------
DATA_DIR = Path(os.environ.get("AIRBNB_DATA_DIR", r"D:\data_in_the_wild"))

LISTINGS_CSV = DATA_DIR / "listings_detailed.csv"      # INPUT (Inside Airbnb, detailed file)
SAMPLE_CSV = DATA_DIR / "sample_listings.csv"          # step 1: the 450 drawn listings
RESERVE_CSV = DATA_DIR / "sample_reserve.csv"          # step 1: replacements, in draw order
PHOTOS_DIR = DATA_DIR / "airbnb_photos"                # one folder per listing id; after step 3 ONLY the final 450
EXCLUDED_DIR = DATA_DIR / "airbnb_photos_excluded"     # step 3 moves failed / replaced / unused listings here
DOWNLOAD_LOG = DATA_DIR / "download_log.csv"           # step 2: what happened per listing (not in the photo folder)
PACKAGES_DIR = DATA_DIR / "annotator_packages"         # step 3 (--package): one zip per annotator
FINAL_SAMPLE_CSV = DATA_DIR / "final_sample.csv"       # step 3: all columns, 450 good listings
FINAL_IDS_CSV = DATA_DIR / "final_sample_ids.csv"      # step 3: slim file, safe to commit
ANNOTATION_DIR = DATA_DIR / "annotation_sheets"        # step 3: blind sheets, one per annotator
MANIFEST_JSON = DATA_DIR / "run_manifest.json"         # parameters, versions, file hashes

# ----------------------------- sampling (step 1) -----------------------------
SEED = 42
GROUPS = ["single", "2-5", "6+"]          # host portfolio size: 1 | 2-5 | more than 5
N_PER_GROUP = 150
N_SHARED_TOTAL = 50                       # labelled by ALL annotators (agreement set)
N_ANNOTATORS = 4
N_RESERVE_PER_GROUP = 40                  # replacements for listings with unusable photos
MAX_PER_HOST = 2                          # cap per host (raised automatically if too few hosts)
ROOM_TYPES = None                         # None = all room types, or e.g. ["Entire home/apt"]

# Must be non-missing. price / last_review / reviews_per_month / license are deliberately NOT
# required (missing for structural reasons; requiring them would bias the sample).
# `neighbourhood` and `picture_url` are checked in addition.
REQUIRED_COLS = ["id", "host_id", "latitude", "longitude", "room_type",
                 "minimum_nights", "availability_365", "calculated_host_listings_count"]
NUMERIC_COLS = ["latitude", "longitude", "minimum_nights", "availability_365",
                "calculated_host_listings_count"]
# Free-text columns with line breaks (the "gaps" between rows); not needed downstream.
DROP_TEXT_COLS = ["description", "neighborhood_overview", "host_about", "price_quote_raw"]

# ----------------------------- photos (step 2/3) -----------------------------
PHOTO_MODE = "browser"      # "cover" (1 photo) | "all" (static page, often incomplete) | "browser"
MIN_PHOTOS = 3              # a listing needs at least this many photos to be annotated
IMG_WIDTH = 1200            # requested photo width in pixels
MIN_DELAY, MAX_DELAY = 2.0, 5.0   # polite pause (seconds) between listing pages
MAX_CONSECUTIVE_BLOCKS = 5  # stop if Airbnb answers 403/429 this many times in a row

# ----------------------------- annotation sheets -----------------------------
LABELS = ["lived_in", "hybrid_unclear", "commercial"]
