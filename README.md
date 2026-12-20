# Project for Data in the Wild course (Autumn 2026)

---

### *From Home-Sharing to Professional Accommodation? Identifying Lived-In and Commercial Airbnb Listings in Copenhagen*


## Project Structure

```text
├── EDA/
│   └── Exploratory data analysis of Airbnb listings
│
├── airbnb-osm-features/
│   └── Collection and analysis of geographical features using OpenStreetMap
│
├── annotation_analysis/
│   └── Analysis of photo-based annotations and inter-annotator agreement
│
├── annotations+guide/
│   └── Manual annotation files and annotation guidelines
│
├── descriptions_analysis/
│   └── Textual analysis of Airbnb listing descriptions
│
├── model/
│   └── Predictive modelling and model evaluation
│
├── sampling_&_photo_pipeline/
│   └── Listing sampling, photo collection and description extraction
│
├── listings_detailed.csv
│   └── Raw Inside Airbnb listing dataset (to be removed)
│
├── .gitignore
│   └── Files and directories excluded from version control
│
└── README.md
    └── Project documentation
```

## Data and Reproducibility

The project uses publicly available listing data from Inside Airbnb,
combined with manual photo annotations, listing descriptions and
geographical features extracted from OpenStreetMap.

- Inside Airbnb: https://insideairbnb.com/get-the-data/
- OpenStreetMap: https://www.openstreetmap.org/

  
## What to Commit, What Not

**Commit:**
- Analysis scripts and Jupyter notebooks
- `final_sample_ids.csv`
- `run_manifest.json`
- `download_log.csv`
- Completed annotation sheets and annotation guidelines
- Generated results and visualisations

**Do not commit:**
- Raw Inside Airbnb datasets
- Downloaded Airbnb listing photographs
- Temporary files and notebook checkpoints
- Local environment files
