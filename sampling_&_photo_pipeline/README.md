# Sampling & photo and description pipeline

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
| `scrape_descriptions.py` | Step 4: scrape the full listing descriptions (the Inside Airbnb text is cut at about 500 characters) of the final sample. |

## Setup

```bash
python -m venv .venv && .venv\Scripts\activate        # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium                          # only for PHOTO_MODE = "browser"
```
Download **`listings.csv.gz`** (the *detailed* file) for Copenhagen from <https://insideairbnb.com/get-the-data/>,
unzip it and save it as `listings_detailed.csv` in the data folder (`DATA_DIR` in `config.py`, or set the
environment variable `AIRBNB_DATA_DIR`). Use one single scrape for everything.

## Run

```bash
python sample_listings.py                      # -> sample_listings.csv, sample_reserve.csv, run_manifest.json
python download_photos.py --limit 5            # test on 5 listings first
python download_photos.py                      # all 450 (resumable: just run again after a crash)
python download_photos.py --redo-below 5       # only retry listings that failed / have < 5 photos
python finalize_sample.py --package            # -> final_sample.csv, final_sample_ids.csv, annotation sheets, zips
python scrape_descriptions.py --debug-id <id> --headed   # check one listing first
python scrape_descriptions.py --limit 5 --headed         # small test
python scrape_descriptions.py                            # all listings of final_sample_ids.csv (resumable)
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
| `descriptions_full.jsonl` | Scraped descriptions. Host-written text, may contain names or phone numbers: **do not commit**. |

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
  
### Ethical and Legal Considerations
Although [Airbnb's Terms of Service](https://www.airbnb.com/help/article/2908) (Sections 11.1) restrict automated data collection,
European copyright legislation provides exceptions for text and data mining
conducted for scientific research under Article 3 of
[Directive (EU) 2019/790](https://eur-lex.europa.eu/eli/dir/2019/790/oj),
implemented in Denmark through Section 11 c of the
[Danish Copyright Act](https://www.retsinformation.dk/eli/lta/2023/1093).  
*This project was conducted for non-commercial academic
purposes as part of the Data in the Wild course at the
IT University of Copenhagen (ITU), a public research
university falling within the definition of a research
organisation under Article 2(1) of Directive (EU) 2019/790. In line with the data security considerations outlined in Article 3(2),
all collected photographs and full listing descriptions were stored locally on hard drives, with access restricted to the four members of
the research group.*

