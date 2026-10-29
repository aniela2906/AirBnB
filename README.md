# Project for Data in the Wild course (Autumn 2026)

---

### *From Home-Sharing to Professional Accommodation? Identifying Lived-In and Commercial Airbnb Listings in Copenhagen*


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
