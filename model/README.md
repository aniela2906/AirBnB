# Predictive Modelling and SHAP Analysis

This folder contains the XGBoost modelling pipeline and SHAP 
analysis used to identify the features that distinguish lived-in 
and commercially presented Airbnb listings.

## Folder Structure

```text
├── XG_Boost/
│   └── XGBoost model training, evaluation and SHAP analysis
│
└── README.md
    └── Folder documentation
```

## Dataset Preparation

The dataset `450_listings_with_PCA_and_NLP.csv` is not included 
in this repository due to privacy concerns.

To reproduce the modelling results, run the 
[merging_datasets_for_SHAP.ipynb](../EDA/merging_datasets_for_SHAP.ipynb) 
notebook located in the `EDA/` folder to prepare the input dataset.

Place the generated dataset in the `model/XG_Boost/` directory before 
running the XGBoost modelling pipeline.


### Dataset overview

The final dataset, `450_listings_with_PCA_and_NLP.csv`, contains **450 listings and 77 columns**.

| Feature group | Columns | Description | Use in XGBoost |
|---|---:|---|---|
| Original Airbnb dataset | 32 | Listing characteristics, host information, behavioural variables, location information and photo-based labels | Select relevant predictors |
| PCA components | 20 | Reduced numerical representations of listing descriptions (`PC1`–`PC20`) | Compare 10, 15 and 20 PCs |
| NLP style features | 25 | Interpretable description characteristics, including length, structure and word-list frequencies | Include as predictors |
| **Total** | **77** | **450 listings** | |

The original 32 columns include identifiers and the target label, so not all columns should be used as predictors.

### PCA methodology

Sentence embeddings were generated using `all-mpnet-base-v2`, producing 768 numerical dimensions per listing.

PCA was applied to reduce dimensionality while retaining variation in the descriptions.

| Principal components | Cumulative explained variance |
|---|---:|
| 5 | 32.24% |
| 10 | 44.11% |
| 15 | 51.84% |
| 20 | 57.99% |
| 30 | 66.82% |

**Decision:** We exported 20 principal components, reducing the original embedding dimensionality by approximately 97.4%.  
Downstream XGBoost analysis compared in an exploratory check **10, 15 and 20 components** to evaluate whether additional semantic information improves predictive performance.

### Missing embeddings

Of the 450 labelled listings, 433 have corresponding description embeddings and NLP features.

| Data availability | Listings |
|---|---:|
| Total labelled listings | 450 |
| Listings with NLP features and embeddings | 433 |
| Listings without NLP features and embeddings | 17 |

