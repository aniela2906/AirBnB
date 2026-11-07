# Annotation Analysis

<details>
<summary><strong>1. Dataset Creation - create_datasets.py</strong></summary>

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
| `lived_in` | 278 | 46.3% |
| `commercial` | 229 | 38.2% |
| `ambiguous_evidence` | 49 | 8.2% |
| `insufficient_evidence` | 44 | 7.3% |
| **Total** | **600** | **100%** |

#### 1.2 Agreement patterns among shared listings

All four annotators independently classified the same 50 listings. The vote patterns show how frequently their annotations agreed.

| Vote pattern | Description | Listings | Percentage |
|---|---|---:|---:|
| 4–0 | Unanimous agreement | 37 | 74% |
| 3–1 | Majority agreement | 3 | 6% |
| 2–1–1 | Plurality (two annotators agree) | 9 | 18% |
| 2–2 | Tie between two labels | 1 | 2% |
| 1–1–1–1 | All four annotators disagree | 0 | 0% |
| **Total** | | **50** | **100%** |

**Key observation:** 80% of shared listings received a label supported by at least three annotators, while 74% achieved unanimous agreement.

#### 1.3 Consensus label distribution

For each shared listing, the label with the highest number of votes was selected as the final label, provided there was a unique winner.

| Consensus label | Listings |
|---|---:|
| `lived_in` | 26 |
| `commercial` | 17 |
| `ambiguous_evidence` | 3 |
| `insufficient_evidence` | 3 |
| Unresolved | 1 |
| **Total** | **50** |

One listing had no unique winning label and was therefore excluded from label-based analyses.

| Listing ID | Vote pattern | Reason |
|---|---|---|
| `567935381950823722` | 2–2 | Tie between `insufficient_evidence` (A1, A2) and `commercial` (A3, A4) |

This listing remains in the exported dataset with a missing final label, allowing it to be reviewed or adjudicated later.

Additionally, **9 shared listings** received their final label through plurality agreement (2 out of 4 annotators), rather than majority agreement.

#### 1.4 Final dataset distribution

The final dataset contains 450 unique listings, of which **449 have an assigned final label**.

| Final label | Listings | Percentage of labeled listings |
|---|---:|---:|
| `lived_in` | 204 | 45.4% |
| `commercial` | 174 | 38.8% |
| `ambiguous_evidence` | 40 | 8.9% |
| `insufficient_evidence` | 31 | 6.9% |
| **Total labeled** | **449** | **100%** |
| Unresolved (excluded from label-based analysis) | 1 | — |

**Key observation:** Most listings were classified as either `lived_in` or `commercial` (84.2% of labeled listings). The remaining 15.8% were classified as ambiguous or having insufficient evidence.

### Generated files

The script creates three CSV files inside `datasets/`:

| File | Rows | Description |
|---|---:|---|
| `merged_annotations.csv` | 600 | All individual annotations, including annotator IDs, labels, confidence scores, notes, and listing metadata. |
| `consensus_shared_50.csv` | 50 | The four annotators' labels and confidence scores for shared listings, including consensus labels and agreement information. |
| `final_dataset_450.csv` | 450 | One row per unique listing, containing the final label and metadata for exploratory analysis. |

***Note:** Airbnb listing IDs can exceed Excel's 15-digit numeric precision. The script preserves IDs as strings and reconstructs damaged IDs from listing URLs when necessary. When opening the generated CSVs in Excel, import the `id` column as text.*

</details>

<details>
<summary><strong>2. Inter-Annotator Agreement - annotator_agreement.py</strong></summary>

### Overview

The `annotator_agreement.py` script evaluates the consistency of the manual Airbnb listing classifications across four annotators (A1–A4).

All four annotators classified the same **50 shared listings**, allowing us to assess how reliably the annotation categories were applied.

The analysis includes:

- **Cohen's kappa (κ):** Measures agreement between pairs of annotators, accounting for agreement expected by chance.
- **Fleiss' kappa (κ):** Measures overall agreement among all four annotators.
- **Krippendorff's alpha (α):** Measures overall agreement and supports different disagreement penalties.
- **Exact percentage agreement:** Measures the proportion of identical labels without correcting for chance.
- **Bootstrap confidence intervals:** Quantify uncertainty in the estimated agreement scores.

### How to run

Run the following command from the `annotation_analysis/` directory after completing Step 1 (`create_datasets.py`):

```bash
python annotator_agreement.py --input datasets/consensus_shared_50.csv --out-dir results
```

| Argument | Description |
|---|---|
| `--input` | Path to the CSV containing the 50 shared listings and the labels assigned by all four annotators. |
| `--out-dir` | Directory where the calculated agreement statistics and visualizations are saved. |

### What the script does

1. **Loads and validates the data:** Checks that the 50 shared listings contain valid annotations from all four annotators.
2. **Calculates overall agreement:** Computes weighted and unweighted Fleiss' kappa and Krippendorff's alpha.
3. **Calculates pairwise agreement:** Computes Cohen's kappa and exact agreement for all six annotator pairs.
4. **Examines label-specific agreement:** Identifies which annotation categories were applied most consistently.
5. **Performs additional reliability analyses:** Examines uncertainty labels, confidence scores, alternative disagreement weights, and leave-one-annotator-out results.
6. **Generates results:** Saves the agreement statistics and figures to the `results/` directory.

### Results

#### 2.1 Overall inter-annotator agreement

The table summarizes agreement across all four annotators and 50 shared listings.

| Metric | Score | 95% Bootstrap CI |
|---|---:|---|
| Fleiss' κ (unweighted) | 0.530 | [0.383, 0.664] |
| Fleiss' κ (weighted) | **0.625** | [0.474, 0.760] |
| Krippendorff's α (unweighted) | 0.533 | [0.385, 0.664] |
| Krippendorff's α (weighted) | **0.627** | [0.481, 0.746] |
| Mean pairwise exact agreement | 71.0% | [61.3%, 80.7%] |

**Key observation:** Overall agreement was moderate under exact category matching (unweighted Fleiss' κ = 0.530). Weighted agreement was higher (κ = 0.625), reflecting the reduced penalty assigned to disagreements involving uncertain or insufficient evidence.

The weighted results should be interpreted alongside the unweighted measures because they depend on the chosen disagreement penalties.

#### 2.2 Weighted vs. unweighted agreement

Unweighted agreement treats every disagreement equally, regardless of which labels are involved.

Weighted agreement distinguishes between different types of disagreement based on the interpretation of the annotation categories.

The following disagreement penalties were used:

| Label comparison | Penalty |
|---|---:|
| Identical labels | 0.0 |
| `lived_in` vs. `commercial` | 1.0 |
| `lived_in` vs. `ambiguous_evidence` | 0.5 |
| `commercial` vs. `ambiguous_evidence` | 0.5 |
| `insufficient_evidence` vs. any other label | 1.0 |

**Rationale:** A direct disagreement between `lived_in` and `commercial` represents conflicting interpretations of the property.

In contrast, `ambiguous_evidence` indicates that the available photographs do not support a clear classification, while `insufficient_evidence` indicates that too few usable photographs were available to make a judgment.

These uncertainty-related disagreements therefore receive a reduced penalty of 0.5 rather than 1.0.

The weighting scheme is a methodological choice, so unweighted results and sensitivity analyses are also reported.

#### 2.3 Pairwise agreement between annotators

Cohen's kappa was calculated for all six annotator pairs.

| Annotator pair | Unweighted Cohen's κ | Weighted Cohen's κ | Exact agreement |
|---|---:|---:|---:|
| A1–A2 | 0.531 | 0.653 | 68% |
| A1–A3 | 0.714 | **0.775** | 82% |
| A1–A4 | 0.516 | 0.611 | 72% |
| A2–A3 | 0.499 | 0.578 | 66% |
| A2–A4 | 0.329 | 0.419 | 56% |
| A3–A4 | 0.663 | 0.763 | 82% |

**Key observations:**

- The highest weighted agreement was between **A1 and A3 (κ = 0.775)**.
- The lowest weighted agreement was between **A2 and A4 (κ = 0.419)**.
- A1–A3 and A3–A4 achieved the highest exact agreement (82%).
- Differences between annotator pairs suggest variation in how the classification criteria were interpreted.

#### 2.4 Category-specific agreement

Per-label Fleiss' kappa was calculated to identify which categories were applied most consistently.

| Label | Fleiss' κ (vs. rest) | Share of all votes |
|---|---:|---:|
| `commercial` | 0.672 | 35.5% |
| `lived_in` | 0.580 | 49.5% |
| `insufficient_evidence` | 0.366 | 8.0% |
| `ambiguous_evidence` | 0.027 | 7.0% |

**Key observation:** The `commercial` category showed the highest agreement (κ = 0.672), followed by `lived_in` (κ = 0.580).

The `ambiguous_evidence` category showed particularly low agreement (κ = 0.027), indicating that annotators rarely agreed beyond chance on when this category should be assigned.

This suggests that uncertainty-related categories were more difficult to apply consistently than clearly lived-in or commercial classifications.

#### 2.5 Differences in label usage

The table shows how often each annotator assigned each category across the 50 shared listings.

| Annotator | `lived_in` | `ambiguous_evidence` | `commercial` | `insufficient_evidence` |
|---|---:|---:|---:|---:|
| A1 | 22 | 4 | 19 | 5 |
| A2 | 16 | 7 | 20 | 7 |
| A3 | 26 | 3 | 17 | 4 |
| A4 | 35 | 0 | 15 | 0 |

**Key observations:**

- A4 classified all 50 listings as either `lived_in` or `commercial`, without using either uncertainty category.
- A2 used uncertainty categories most frequently (14 out of 50 listings).
- A3 classified 26 listings as `lived_in`, while A4 classified 35 as `lived_in`.

These differences suggest that annotators applied different thresholds when deciding whether the available visual evidence was sufficient for classification.

#### 2.6 Additional reliability analyses

To investigate specific sources of disagreement, the script calculates additional agreement measures.

| Analysis | Metric | Score |
|---|---|---:|
| Insufficient evidence vs. judged | Fleiss' κ | 0.366 |
| Insufficient evidence vs. judged | Krippendorff's α | 0.369 |
| Three-category scale (insufficient ratings treated as missing) | Weighted Krippendorff's α | 0.666 |
| Three-category scale (insufficient ratings treated as missing) | Unweighted Krippendorff's α | 0.584 |
| Confidence-score agreement for `lived_in`/`commercial` ratings | Ordinal Krippendorff's α | 0.167 |

The three-category analysis excludes individual `insufficient_evidence` ratings and measures agreement on the remaining categories: `lived_in`, `ambiguous_evidence`, and `commercial`.

**Key observations:**

- Agreement about whether evidence was sufficient was relatively low (κ = 0.366).
- Weighted agreement among the three remaining categories was higher (α = 0.666).
- Confidence-score agreement was low (α = 0.167), suggesting that annotators differed in how they expressed certainty.

#### 2.7 Sensitivity to disagreement weights

Weighted agreement depends on the penalty assigned to each type of disagreement. The script therefore tests several alternative weighting schemes.

| Ambiguous penalty | Insufficient penalty | Weighted Fleiss' κ | Weighted Krippendorff's α |
|---:|---:|---:|---:|
| 0.25 | 1.00 | 0.626 | 0.628 |
| 0.50 | 1.00 | 0.591 | 0.593 |
| 0.75 | 1.00 | 0.559 | 0.561 |
| 1.00 | 1.00 | 0.530 | 0.533 |
| 0.50 | 0.75 | 0.607 | 0.609 |
| **0.50** | **0.50** | **0.625** | **0.627** |

The selected default uses a penalty of 0.5 for disagreements involving either uncertainty category.

**Key observation:** Weighted Fleiss' kappa varies between 0.530 and 0.626 across the tested penalty combinations. This demonstrates that agreement estimates depend partly on how different types of disagreement are weighted.

#### 2.8 Leave-one-annotator-out analysis

To examine the influence of individual annotators, overall agreement was recalculated after excluding one annotator at a time.

| Excluded annotator | Fleiss' κ (unweighted) | Fleiss' κ (weighted) | Krippendorff's α (weighted) |
|---|---:|---:|---:|
| A1 | 0.472 | 0.571 | 0.573 |
| A2 | 0.627 | **0.712** | **0.714** |
| A3 | 0.442 | 0.547 | 0.550 |
| A4 | 0.575 | 0.666 | 0.668 |

**Key observation:** Agreement increased most when A2 was excluded (weighted Fleiss' κ = 0.712).

This suggests that A2's annotation decisions differed more from the other annotators' decisions. However, lower agreement does not necessarily mean that an annotator's classifications were incorrect.

### Agreement visualization

The script generates a pairwise Cohen's kappa heatmap comparing the six annotator pairs.

![Pairwise Cohen's kappa heatmap](results/fig_agreement_pairwise_kappa.png)

The heatmap provides a visual overview of differences in pairwise agreement.

### Summary

The inter-annotator agreement analysis indicates moderate exact-category agreement, with higher agreement when uncertainty-related disagreements receive reduced penalties.

**Main findings:**

- Unweighted Fleiss' κ = **0.530** and unweighted Krippendorff's α = **0.533**.
- Weighted Fleiss' κ = **0.625** and weighted Krippendorff's α = **0.627**.
- Mean pairwise exact agreement = **71%**.
- `commercial` and `lived_in` were the most consistently applied categories.
- `ambiguous_evidence` showed particularly low agreement.
- Annotators differed in how frequently they used uncertainty categories.

Overall, the results suggest that distinguishing clearly lived-in from commercial listings was more consistent than determining when the available photographic evidence was ambiguous or insufficient.

**Methodological note:** The reported results use the current annotation files, including any labels revised after cross-annotator review. They should therefore be identified as *post-review agreement estimates* rather than independent initial inter-annotator reliability. Original independent annotations should be preserved and reported separately where available.
  
</details>
  
