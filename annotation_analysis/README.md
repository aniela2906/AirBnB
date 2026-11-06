# Annotation Analysis

## 1. Dataset Creation - `create_datasets.py`

### Overview

The `create_datasets.py` script combines and validates the manually annotated Airbnb listings from four annotators (A1–A4) and produces the datasets used for subsequent analysis.

The annotation process covers **450 unique Airbnb listings in Copenhagen**:

- **400 listings** annotated independently by one annotator (100 per annotator).
- **50 shared listings** annotated by all four annotators to assess inter-annotator agreement.
- **600 annotations** in total, with each annotator contributing 150 annotations.

Each listing was assigned one of four labels: `lived_in`, `commercial`, `ambiguous_evidence`, or `insufficient_evidence`, together with a confidence score and optional notes.

### How to run

Run the following command from the `annotation_analysis/` directory:

```bash
python create_datasets.py --data-dir . --annotations-dir "annotations+guide" --out-dir datasets
```

**Arguments:**

| Argument | Description |
|---|---|
| `--data-dir` | Directory containing `final_sample_ids.csv` (`.` means the current directory). |
| `--annotations-dir` | Directory containing the four annotation Excel files (`annotation_A1.xlsx`–`annotation_A4.xlsx`). |
| `--out-dir` | Directory where the generated CSV datasets will be saved. |

Replace `"annotations+guide"` with the path to your own annotation folder if needed.

### What the script does

1. **Loads and validates the data:** Checks listing IDs, annotation labels, confidence scores, notes, duplicates, and consistency across the four annotation files.
2. **Merges annotations:** Combines all 600 annotations into one dataset while preserving annotator identifiers and listing metadata.
3. **Determines consensus labels:** For the 50 shared listings, selects the label receiving the most votes. Listings without a unique winning label remain unresolved.
4. **Creates the final dataset:** Combines the 400 individually annotated listings with the consensus results for the 50 shared listings.

### Results

#### 1.1 Distribution of all annotations

The following table presents the distribution of labels across all **600 individual annotations**, including repeated annotations of the 50 shared listings.

| Label | Count | Percentage |
|---|---:|---:|
| `lived_in` | 277 | 46.2% |
| `commercial` | 228 | 38.0% |
| `ambiguous_evidence` | 51 | 8.5% |
| `insufficient_evidence` | 44 | 7.3% |
| **Total** | **600** | **100%** |

#### 1.2 Agreement patterns among shared listings

All four annotators independently classified the same 50 listings. The vote patterns show how frequently their annotations agreed.

| Vote pattern | Description | Listings | Percentage |
|---|---|---:|---:|
| 4–0 | Unanimous agreement | 28 | 56% |
| 3–1 | Majority agreement | 11 | 22% |
| 2–1–1 | Plurality (two annotators agree) | 8 | 16% |
| 2–2 | Tie between two labels | 2 | 4% |
| 1–1–1–1 | All four annotators disagree | 1 | 2% |
| **Total** | | **50** | **100%** |

**Key observation:** 78% of shared listings received a label supported by at least three annotators, while 56% achieved unanimous agreement.

#### 1.3 Consensus label distribution

For each shared listing, the label with the highest number of votes was selected as the final label, provided there was a unique winner.

| Consensus label | Listings |
|---|---:|
| `lived_in` | 26 |
| `commercial` | 17 |
| `ambiguous_evidence` | 1 |
| `insufficient_evidence` | 3 |
| Unresolved | 3 |
| **Total** | **50** |

Three listings had no unique winning label and were therefore excluded from label-based analyses.

| Listing ID | Vote pattern | Reason |
|---|---|---|
| `43846413` | 2–2 | Tie between `lived_in` and `ambiguous_evidence` |
| `567935381950823722` | 2–2 | Tie between `insufficient_evidence` and `commercial` |
| `748289209679821420` | 1–1–1–1 | All four labels received one vote |

These listings remain in the exported dataset with missing final labels, allowing them to be reviewed or adjudicated later.

#### 1.4 Final dataset distribution

The final dataset contains 450 unique listings, of which **447 have an assigned final label**.

| Final label | Listings | Percentage of labeled listings |
|---|---:|---:|
| `lived_in` | 204 | 45.6% |
| `commercial` | 174 | 38.9% |
| `ambiguous_evidence` | 38 | 8.5% |
| `insufficient_evidence` | 31 | 6.9% |
| **Total labeled** | **447** | **100%** |
| Unresolved (excluded from label-based analysis) | 3 | — |

**Key observation:** Most listings were classified as either `lived_in` or `commercial` (84.6% of labeled listings). The remaining 15.4% were classified as ambiguous or having insufficient evidence.

### Generated files

The script creates three CSV files inside `datasets/`:

| File | Rows | Description |
|---|---:|---|
| `merged_annotations.csv` | 600 | All individual annotations, including annotator IDs, labels, confidence scores, notes, and listing metadata. |
| `consensus_shared_50.csv` | 50 | The four annotators' labels and confidence scores for shared listings, including consensus labels and agreement information. |
| `final_dataset_450.csv` | 450 | One row per unique listing, containing the final label and metadata for exploratory analysis. |

***Note:** Airbnb listing IDs can exceed Excel's 15-digit numeric precision. The script preserves IDs as strings and reconstructs damaged IDs from listing URLs when necessary. When opening the generated CSVs in Excel, import the `id` column as text.*
