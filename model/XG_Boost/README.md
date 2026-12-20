# XGBoost Modelling and SHAP Analysis

This folder contains the predictive modelling and feature importance
analysis used to investigate how operational, geographic and linguistic
characteristics distinguish lived-in and commercially presented
Airbnb listings in Copenhagen.

XGBoost is used as the primary classification model, with logistic
regression serving as a baseline for comparison.

## Folder Structure

```text
├── XG_boost.ipynb
│   └── Data preprocessing, model training, cross-validation,
│       feature group comparison and SHAP analysis
│
├── auc_table.csv
│   └── ROC-AUC results across models and feature combinations
│
├── shap_all_features.csv
│   └── SHAP importance scores for individual features
│
├── shap_groups.csv
│   └── Aggregated SHAP importance scores by feature group
│
├── shap.png
│   └── SHAP beeswarm plot showing feature contributions
│
├── shap_top10.png
│   └── Ten most important features according to SHAP
│
├── CPH_map.png
│   └── Spatial distribution of annotated listings in Copenhagen
│
└── README.md
    └── Folder documentation
```

## Input Dataset

The notebook requires `450_listings_with_PCA_and_NLP.csv`,
containing 450 listings and 77 columns.

*The dataset is not included in the repository due to privacy concerns.*

To reconstruct the input dataset, refer to the data preparation
pipeline in the [merging_datasets_for_SHAP.ipynb](../../EDA/merging_datasets_for_SHAP.ipynb).

The notebook retains only listings with definitive photo-based labels:

| Label | Target value | Number of listings |
|---|---:|---:|
| `lived_in` | 0 | 204 |
| `commercial` | 1 | 174 |
| **Total** | | **378** |

Listings classified as `ambiguous_evidence` or
`insufficient_evidence`, as well as listings without a final
label, are excluded from model training.

## Feature Groups

The predictors are divided into three main groups corresponding
to the research question.

| Feature group | Subgroups | Original features |
|---|---|---:|
| Operational | Host characteristics, availability, listing characteristics | 18 |
| Geographic | Coordinates, neighbourhood and OSM surroundings | 8 |
| Linguistic | Writing style and description embeddings | 35 |
| **Total** | | **61** |

The linguistic group includes 25 writing-style features and the
first 10 PCA components (PC1–PC10) of the description embeddings.

Categorical variables are one-hot encoded, resulting in 94
predictor columns when all three feature groups are combined.

Identifiers, annotation confidence, host group, hotel/hostel tags
and the target label are excluded from the predictors.

## Model Configuration

### XGBoost

| Parameter | Value |
|---|---|
| Model | `XGBClassifier` |
| `n_estimators` | 200 |
| `max_depth` | 3 |
| `learning_rate` | 0.05 |
| `subsample` | 0.8 |
| `colsample_bytree` | 0.8 |
| `eval_metric` | `logloss` |
| `random_state` | 0–4 for cross-validation |
| Final SHAP model seed | 42 |

### Logistic Regression (Baseline)

The baseline model uses a preprocessing pipeline consisting of:

- Median imputation (`SimpleImputer`)
- Feature standardisation (`StandardScaler`)
- Logistic regression (`LogisticRegression`)
- Maximum iterations: 1,000

## Evaluation Strategy

Both models are evaluated using repeated stratified group
cross-validation (`StratifiedGroupKFold`).

| Setting | Value |
|---|---|
| Number of folds | 5 |
| Number of repetitions | 5 |
| Random seeds | 0, 1, 2, 3, 4 |
| Total evaluation scores per configuration | 25 |
| Grouping variable | `host_id` |
| Evaluation metric | ROC-AUC |
| Reported statistics | Mean and standard deviation |

Grouping by `host_id` ensures that listings belonging to the
same host do not appear in both the training and validation
sets within a fold.

## Feature Group Comparison

The models are evaluated across 12 feature combinations to
investigate the predictive contribution of different types of
information.

| Feature combination |
|---|
| Operational (all) |
| Geographic (all) |
| Linguistic (writing features + PC1–PC10) |
| Host portfolio |
| Listing characteristics |
| Availability |
| Writing features |
| Embeddings (PC1–PC10) |
| Operational + geographic |
| Operational + geographic + writing features |
| Operational + geographic + PC1–PC10 |
| All three groups |

An additional geographic comparison evaluates coordinates and
neighbourhood information separately from OSM surroundings.

As a reference, the same model is also trained on randomly
shuffled labels (all three groups combined), which gives an AUC of about 0.49.

## SHAP Analysis

A final XGBoost model is trained on all 378 labelled listings
using the combined operational, geographic and linguistic
feature groups.

SHAP values are calculated using `shap.TreeExplainer` to
investigate the contribution of individual predictors to
the model output.

Feature importance is measured using mean absolute SHAP values.

The importance scores of one-hot encoded categories are summed
to recover the importance of their original variables.

Importance is also aggregated by feature group using:

- Total SHAP importance
- Mean importance per feature
- Number of features in each group

The analysis produces a SHAP beeswarm plot, a top-10 feature
importance plot and CSV tables containing individual and
group-level importance scores.

SHAP results describe the fitted model and should not be
interpreted as causal relationships.

## How to Run

Install the required Python packages:

```bash
pip install pandas numpy matplotlib scikit-learn xgboost shap contextily jupyter
```

1. Reconstruct the input dataset using the data preparation pipeline.
2. Place `450_listings_with_PCA_and_NLP.csv` in this folder.
3. Open `XG_boost.ipynb`.
4. Run the model training, evaluation and SHAP analysis cells.
5. The generated tables and figures are saved in this folder.

## Reproducibility and Limitations

- Random seeds are fixed for cross-validation and final model training.
- Host-level grouping reduces the risk of information leakage
  between training and validation sets.
- The SHAP analysis is based on the model fitted to the full
  labelled sample, rather than held-out validation observations.
- Photo-based labels represent the visual presentation of listings,
  not independently verified commercial or residential use.
- The input dataset is excluded from version control for privacy reasons.
