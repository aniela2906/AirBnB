# OSM surroundings features for Copenhagen Airbnb listings

Computes, for **every** listing in Inside Airbnb's `listings_detailed.csv`, how many
food & drink places and attractions are within 500 m, and how far the nearest
attraction, rail station and metro station are. Uses OpenStreetMap, no API key needed.

## Folder Structure

```text
├── data/
│   ├── raw/
│   │   └── Input datasets and cached OSM data
│   └── processed/
│       └── Generated geographical features
│
├── src/
│   └── build_map_features.py
│       └── OSM feature extraction pipeline
│
├── requirements.txt
│   └── Python dependencies
│
└── README.md
    └── Folder documentation
```

## Run
```bash
pip install -r requirements.txt
# put Inside Airbnb's detailed file here:
#   data/raw/listings_detailed.csv
python src/build_map_features.py            # downloads POIs on first run, then uses cache
```
Output: `data/processed/listing_map_features.csv`. Join it to the rest of the listing data on `id`.

## Output columns
| Column | Meaning |
|---|---|
| `n_food_drink_500m` | restaurants, cafes, bars and pubs within 500 m |
| `n_attraction_500m` | attractions, museums, galleries, zoo/aquarium/theme parks within 500 m |
| `dist_nearest_attraction_m` | straight-line metres to the nearest attraction |
| `dist_nearest_station_m` | straight-line metres to the nearest rail station (metro, S-tog, regional, intercity) |
| `dist_nearest_metro_station_m` | straight-line metres to the nearest metro station only |

Distances are computed in EPSG:25832 (metres). The radius is the single constant `RADIUS_M` in the script.

## Reproducibility
- OSM POIs are downloaded once and **cached in `data/raw/osm_pois.gpkg`**, with
  `osm_pois_meta.json` (retrieval timestamp, tags, versions). **Commit both files.**
  This allows the same OSM data to be reused without re-downloading,
  supporting reproducibility when the same listing dataset and
  software versions are used.
- Re-download only on purpose: `python src/build_map_features.py --refresh`.
- Optional: set `OSM_SNAPSHOT_DATE` in the script to pin OSM to a date.
- Inside Airbnb scrape date used: 25 September, 2026

## Methodological notes
- Airbnb listing coordinates are approximate and may be displaced
  by up to 150 m for privacy reasons. Although a 500 m radius
  reduces sensitivity to this uncertainty, POI counts and distance
  measurements should still be interpreted cautiously.
- Food & drink is an amenity-density measure (general urban activity), not a direct tourism measure.
- OSM completeness varies, especially for small cafes and minor attractions. A POI mapped as both a node and a building could rarely be double counted.
- Bus stops are deliberately excluded due to their widespread
  coverage in Copenhagen and the lack of service frequency
  information in OSM. Public transport accessibility is therefore
  measured using rail and metro stations only.
- Metro stations are identified via OSM `station=subway` / `subway=yes`; the script stops if none are found and warns if fewer than 20 are found.

## Data sources and credits
- Listings: Inside Airbnb (https://insideairbnb.com/get-the-data/), Copenhagen, snapshot date above. Not included in this repo; download `listings_detailed.csv` and place it in `data/raw/`.
- Map data © OpenStreetMap contributors (https://www.openstreetmap.org/copyright).


<details>
<summary><b>How to Run the Project </b></summary>

## How to Run the Project

The project consists of several interconnected stages, starting
with data collection and ending with predictive modelling and
SHAP feature importance analysis.

The following execution order is recommended to reproduce
the results presented in the report.

### 1. Download the original dataset

Download the detailed Copenhagen listings dataset from
[Inside Airbnb](https://insideairbnb.com/get-the-data/).

The dataset used in this project corresponds to the
25 September 2026 release.

The original dataset is not included in this repository
due to privacy concerns.

### 2. Listing sampling and photo collection

Folder: [sampling_&_photo_pipeline](./sampling_%26_photo_pipeline/)

- Prepare the original Airbnb dataset.
- Divide listings into host portfolio groups.
- Select a stratified sample of 450 listings.
- Collect listing photographs and descriptions.
- Prepare the files required for manual annotation.

Follow the instructions provided in the folder's README.

### 3. Initial Exploratory Data Analysis (EDA)

Folder: [EDA](./EDA/)

Run the following notebooks to explore the original dataset
and the selected sample:

- `listing_analysis.ipynb`
- `EDA_all_and_sample.ipynb`

This stage investigates listing characteristics, host portfolio
groups and differences between the full dataset and the sample.

### 4. Manual photo annotation

Folder: [annotations+guide](./annotations%2Bguide/)

The sampled listings are manually classified according to
the criteria defined in the annotation guide.

Four annotators independently annotated 150 listings each,
including 50 shared listings used to evaluate agreement.

The completed annotation sheets are already provided in
the repository, so manual annotation does not need to be
repeated to reproduce the subsequent analysis.

### 5. Annotation processing and agreement

Folder: [annotation_analysis](./annotation_analysis/)

- Merge the individual annotation sheets.
- Calculate inter-annotator agreement.
- Determine consensus labels.
- Generate the final annotated dataset.

Follow the instructions in the folder's README.

Once the final labels are available, run:

- `EDA/Sample_EDA_for_labels.ipynb`

This notebook compares lived-in and commercially presented
listings across different Airbnb characteristics.

### 6. OpenStreetMap feature extraction

Folder: [airbnb-osm-features](./airbnb-osm-features/)

Generate geographical features using OpenStreetMap, including:

- Food and drink establishments within 500 m.
- Tourist attractions within 500 m.
- Distance to the nearest attraction.
- Distance to the nearest rail station.
- Distance to the nearest metro station.

Follow the instructions in the folder's README.

Once the geographical features and annotation labels are
available, run:

- `EDA/EDA_with_map_features.ipynb`
- `EDA/Neighbourhoods details.ipynb`

These notebooks investigate geographical differences and
the spatial distribution of Airbnb listings across Copenhagen.

### 7. Listing description analysis (NLP)

Folder: [descriptions_analysis](./descriptions_analysis/)

Extract linguistic features from listing descriptions,
including:

- Writing style and structural features.
- Semantic text embeddings.
- Principal Component Analysis (PCA).

The resulting linguistic features are used alongside
operational and geographical features in the final
modelling stage.

Follow the instructions in the folder's README.

### 8. Final dataset preparation

Folder: [EDA](./EDA/)

Notebook:
[merging_datasets_for_SHAP.ipynb](./EDA/merging_datasets_for_SHAP.ipynb)

Combine the outputs from the previous stages:

- Airbnb listing and host characteristics.
- Photo-based annotation labels.
- OpenStreetMap geographical features.
- NLP writing-style features.
- PCA components of description embeddings.

The final modelling dataset is:

`450_listings_with_PCA_and_NLP.csv`

| Feature group | Columns |
|---|---:|
| Airbnb characteristics, identifiers and labels | 32 |
| PCA components | 20 |
| NLP style features | 25 |
| **Total** | **77** |

The dataset contains 450 listings and is not included
in the repository due to privacy concerns.

It must be reconstructed locally before running the
final modelling notebook.

### 9. Predictive modelling and SHAP analysis

Folder: [model/XG_Boost](./model/XG_Boost/)

Notebook: `XG_boost.ipynb`

The final dataset is used to investigate the predictive
importance of operational, geographical and linguistic
features.

Only listings with definitive `lived_in` or `commercial`
labels are retained for classification, resulting in
378 listings.

This stage includes:

- Logistic regression baseline.
- XGBoost classification.
- Repeated host-grouped cross-validation.
- Comparison of feature groups using ROC-AUC.
- SHAP analysis of individual features.
- SHAP analysis of aggregated feature groups.
- Generation of result tables and visualisations.

Detailed model settings, dependencies and execution
instructions are provided in the corresponding README.

## Reproducibility Note

Raw Airbnb data, downloaded photographs and selected
intermediate datasets are excluded from the repository
due to privacy concerns.

The provided scripts, notebooks, annotation sheets and
documentation allow the datasets to be reconstructed
locally.

Each folder contains documentation describing its purpose,
required inputs, generated outputs and execution instructions.

</details>
