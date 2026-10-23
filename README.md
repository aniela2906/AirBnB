# Project for Data in the Wild course (Autumn 2026)

---

### *From Home-Sharing to Professional Accommodation? Identifying Lived-In and Commercial Airbnb Listings in Copenhagen*



# Sampling & photo pipeline

Reproducible pipeline that (1) draws a stratified random sample of Copenhagen Airbnb listings
(grouped by host portfolio size), (2) downloads their photos and (3) produces a final sample of
450 listings with usable photos plus blind annotation sheets for four annotators.

## Layout

| File | Purpose |
|---|---|
| `config.py` | **All** paths and parameters (seed, group sizes, min. photos, ...). Edit only this. |
| `common.py` | Shared helpers (manifest, hashing, CSV tidying). |
| `sample_listings.py` | Step 1: stratified random sample + reserve list. |
| `download_photos.py` | Step 2: photo download (progress bar, resumable). |
| `finalize_sample.py` | Step 3: replace unusable listings from the reserve, write final files + annotation sheets. |

## Setup

```bash
python -m venv .venv && .venv\Scripts\activate        # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium                          # only for PHOTO_MODE = "browser"
```
Download **`listings.csv.gz`** (the *detailed* file) for Copenhagen from <[https://insideairbnb.com/get-the-data/](https://web.archive.org/web/20261023012850/https://insideairbnb.com/get-the-data/)>,
unzip it and save it as `listings_detailed.csv` in the data folder (`DATA_DIR` in `config.py`, or set the
environment variable `AIRBNB_DATA_DIR`). Use one single scrape for everything.

## Run

```bash
python sample_listings.py                      # -> sample_listings.csv, sample_reserve.csv, run_manifest.json
python download_photos.py --limit 5            # test on 5 listings first
python download_photos.py                      # all 450 (resumable: just run again after a crash)
python download_photos.py --redo-below 5       # only retry listings that failed / have < 5 photos
python finalize_sample.py --package            # -> final_sample.csv, final_sample_ids.csv, annotation sheets, zips
```
Useful extras: `--ids 527702 --redo-all` redoes single listings; `--debug-id <id> --mode browser --headed`
compares what each method finds (saved in `DATA_DIR/debug/<id>/`; delete that folder afterwards).
Run the scripts in a terminal (browser mode does not work inside Jupyter).

## Folders after `finalize_sample.py`

| Path (in `DATA_DIR`) | Content |
|---|---|
| `airbnb_photos/<id>/` | **Only the final 450 listings**, nothing else. |
| `airbnb_photos_excluded/` | Failed, replaced and unused listings (moved, not deleted). Not distributed. |
| `annotation_sheets/` | Blind sheets `annotation_A1..A4.xlsx` (id + empty label columns). |
| `annotator_packages/` | `A1..A4_package.zip` (with `--package`): the annotator's 150 listings + sheet + README. **This is what you send to annotators.** |
| `final_sample.csv`, `final_sample_ids.csv` | Full / slim table incl. host group. **Keep away from annotators.** |
| `download_log.csv`, `run_manifest.json` | Provenance. |

## Design

* **Groups** by `calculated_host_listings_count`: single (1), 2-5, 6+ (more than 5); 150 listings each.
* **Eligibility:** no missing values in the fields the analysis needs. `price`, `last_review`,
  `reviews_per_month`, `license` are *not* required because they are missing for structural reasons
  (e.g. price is blank when nothing is bookable) and requiring them would bias the sample.
* **Host cap:** at most `MAX_PER_HOST` listings per host (raised automatically if a group has too few hosts).
* **Annotation design:** 50 shared listings (17/17/16 per group) labelled by everyone for inter-annotator
  agreement, plus 100 individual listings per annotator, balanced over the groups.
* **Replacements:** a listing is valid if its photos downloaded and `>= MIN_PHOTOS` exist. Invalid listings are
  replaced by the next valid listing *of the same group* from the reserve, inheriting the role and annotator slot,
  so group, shared and per-annotator counts stay exact.
* **Blind annotation:** the sheets contain only the listing id and empty label columns. Annotators must not
  see host group, availability or `final_sample.csv`.
* Output files keep the original row order of the input CSV (not sorted by group).

## Reproducibility

* Sampling is deterministic (`SEED` in `config.py`, one seed per group). `sample_listings.py` tells you whether a
  re-run reproduces the existing `sample_listings.csv`.
* `run_manifest.json` stores parameters, Python/pandas versions, the SHA-256 of the input file and of the
  sampled ids. For exact reproduction also freeze your environment: `pip freeze > requirements-lock.txt`.
* Photo downloads depend on the network and on Airbnb, so they are **not** deterministic. The download log
  and `final_sample_ids.csv` are therefore part of the record: commit them to pin the final sample.

## What to commit, what not

Commit: the scripts, `final_sample_ids.csv`, `run_manifest.json`, `download_log.csv`, the filled-in annotation
sheets. **Do not commit** the Inside Airbnb data (check its licence/attribution terms and let others download it
themselves) or the **photos** (they belong to the hosts and can show private homes and people).

## Notes and caveats

* There is no official Airbnb API for photos. `--mode all` / `--mode browser` read public listing pages, which is a
  grey area in Airbnb's terms of service: keep the delays, do not parallelise, use the data for research only.
* `availability_365` is the calendar the host leaves open, not occupancy. Consider the occupancy/revenue
  estimates in the detailed file as an additional (model-based) behavioural measure.
* The 6+ group contains few hosts, so its listings are clustered by host; use host-clustered standard errors
  (cluster on `host_id`) in the analysis.
