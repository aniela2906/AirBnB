# Text analysis of the listing descriptions

Do commercially presented listings also *sound* different? The sampled Copenhagen Airbnb listings were labelled from their **photos** (lived-in / ambiguous / commercial). Here we compare the **descriptions** the hosts wrote. Annotators never saw the descriptions, so text and labels are independent measurements.

## Files

| File | Purpose |
|---|---|
| `descriptions_analysis.ipynb` | The analysis. Run it top to bottom. |
| `description_nlp.py` | All logic (cleaning, features, statistics, models, plots). The notebook only calls it. |
| `checking_descriptions_length.ipynb` | Check that Inside Airbnb cuts most descriptions at about 500 characters, which is why we scrape the full text. |
| `description_features.csv` | Interpretable text features per listing (join on `id`). |
| `description_features_dictionary.csv` | What each feature column means. |
| `description_embeddings.csv` | Sentence embeddings per listing (`all-mpnet-base-v2`), input for PCA. |
| `figures/` | Figures produced by the notebook. |

## What the notebook does

1. **Size and structure:** are commercial descriptions longer and more structured? Shares of descriptions that use each word list.
2. **Style features:** which writing features separate commercial from lived-in descriptions? Effect size (AUC) with a 95% bootstrap interval that resamples whole hosts.
3. **Typical words:** which words and phrases are used by a larger share of commercial or of lived-in hosts (smoothed log-odds; function words and place names removed).
4. **Prediction:** can the text predict the photo label? TF-IDF and style features with logistic regression, host-grouped nested cross-validation, compared with a majority-class baseline.
5. **Export** of the features and embeddings.

## Run

```bash
pip install pandas numpy scipy scikit-learn matplotlib langdetect jupyter
pip install sentence-transformers      # optional, only for the embeddings (large download)
jupyter notebook descriptions_analysis.ipynb
```

Inputs (not in this repo): put them in a data folder and set `AIRBNB_DATA_DIR` or edit `DATA_DIR` in the first cell.
- `450_listings_with_labels.csv` with the columns `id`, `host_id`, `label_final`.
- `descriptions_full.jsonl`, created by `scrape_descriptions.py` in the sampling and photo pipeline folder.

They are not published because the descriptions are host-written text and the data come from Inside Airbnb.

## Notes

- Exploratory: about 400 labelled listings, sampled by host group (not by natural frequency), labels from photos.
- Listings of one host are not independent, so intervals and cross-validation are grouped by `host_id`.
- The word lists (`LEXICONS` in `description_nlp.py`) were defined by us and only work for English text. All descriptions in the sample are English.
- The notebook prints no raw description text, so its outputs can be shared.
