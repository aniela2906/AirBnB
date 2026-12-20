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
- Completed annotation sheets 
- Generated results and visualisations

**Do not commit:**
- Raw Inside Airbnb datasets
- Downloaded Airbnb listing photographs
- Temporary files and notebook checkpoints
- Local environment files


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

The final modelling dataset contains 450 listings
and 77 columns. It must be reconstructed locally
before running the final modelling notebook.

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


</details>

## Reproducibility Note

In accordance with [Inside Airbnb's Data Policies](https://insideairbnb.com/data-policies/),
which discourage the republication of their datasets,
and to minimise privacy risks, raw Airbnb data and
selected derived datasets are not included in this repository.

Additionally, [Airbnb's Terms of Service](https://www.airbnb.com/help/article/2908) (Sections 24.8) 
restrict the distribution and public display
of platform content, including listing photographs,
without appropriate authorisation. Therefore, downloaded
listing photographs are not included in this repository.

*The provided scripts, notebooks, annotation sheets and
documentation allow the datasets to be reconstructed
locally and the analysis to be reproduced.*

**Each folder contains documentation describing its purpose,
required inputs, generated outputs and execution instructions.**
