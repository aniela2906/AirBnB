"""
Shared settings and helper functions for the annotation scripts
===============================================================

Keep this file in the SAME folder as the three scripts that import it:
    01_create_datasets.py          -> creates the dataset files
    02_annotator_agreement.py      -> annotator agreement, based on consensus_shared_50.csv
    03_exploratory_analysis.py     -> exploratory analysis, based on the final / merged / consensus files

Everything that must be identical in all scripts (the label names and their order, colours, the CSV
separator, the random seed) is defined here, once.
"""

from pathlib import Path

import pandas as pd

AMBIGUOUS, INSUFFICIENT = "ambiguous_evidence", "insufficient_evidence"
# Display order: the lived_in - ambiguous - commercial scale first, the separate label last.
LABELS = ["lived_in", AMBIGUOUS, "commercial", INSUFFICIENT]
JUDGED = ["lived_in", "commercial"]          # annotator committed to a judgement; confidence is meaningful
EVIDENCE_LABELS = [AMBIGUOUS, INSUFFICIENT]  # confidence is fixed at 3 for these (set when recoding)
EVIDENCE_CONFIDENCE = 3
SPECTRUM = ["lived_in", AMBIGUOUS, "commercial"]
CONF_LEVELS = [1, 2, 3]

COLORS = {"lived_in": "#4C78A8", AMBIGUOUS: "#BDBDBD", "commercial": "#F58518", INSUFFICIENT: "#636363"}

CSV_SEP = ","  # use ";" if your Excel is set to a European locale and you open the CSVs there
SEED = 42


def section(title):
    print("\n" + "=" * 78)
    print(title)
    print("=" * 78)


def check(condition, message):
    """Hard validation: stop the script if something is wrong with the data."""
    if not condition:
        raise ValueError("DATA CHECK FAILED: " + message)
    print("  [ok] " + message)


def save_table(df, name, folder, index=True):
    df.to_csv(Path(folder) / f"{name}.csv", sep=CSV_SEP, index=index)


def read_dataset(path):
    """
    Read one of the CSV files created by 01_create_datasets.py.
    IDs stay text (they are up to 19 digits long); empty cells become missing values, and the word
    'none' (a note category) is NOT turned into a missing value.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"{path} not found. Run 01_create_datasets.py first, or point the script to the "
                                f"right folder/file with --input / --datasets-dir.")
    return pd.read_csv(path, sep=CSV_SEP, dtype={"id": str, "vote_pattern": str, "host_group": str},
                       keep_default_na=False, na_values=[""])
