#!/usr/bin/env python3
"""
STEP 2 - Inter-annotator agreement
==================================

Input: consensus_shared_50.csv (created by 01_create_datasets.py). It holds the label and confidence that
each of the four annotators gave to the 50 pictures they ALL labelled. Nothing else is needed.

HEADLINE (weighted): Fleiss' kappa and Krippendorff's alpha with partial credit
    lived_in vs commercial ............................ full disagreement (1.0)
    ambiguous_evidence vs lived_in / commercial ....... AMBIGUOUS_PENALTY (0.5)
    insufficient_evidence vs any other label .......... INSUFFICIENT_PENALTY (1.0)
    (insufficient_evidence is a separate label, not part of the lived_in-commercial scale)
REFERENCE: the same two metrics unweighted (every disagreement counts fully).
DIAGNOSTICS that show where the disagreement comes from:
    A. do annotators agree on WHEN the evidence is insufficient?  (insufficient vs judged)
    B. do they agree on the lived_in - ambiguous - commercial scale when they DO judge?
       (insufficient_evidence treated as a missing rating)
Also: percent agreement, per-label kappa, pairwise Cohen's kappa (unweighted and weighted),
leave-one-annotator-out, sensitivity to the penalties, and agreement on confidence
(lived_in / commercial ratings only). Bootstrap 95% CIs resample pictures.

Usage
-----
    python 02_annotator_agreement.py --input datasets/consensus_shared_50.csv --out-dir results/agreement

Requires: pandas, numpy, matplotlib  (+ annotation_common.py in the same folder)
"""

import argparse
import itertools
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # no display needed, we only save figures
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from annotation_common import (AMBIGUOUS, CONF_LEVELS, EVIDENCE_CONFIDENCE, EVIDENCE_LABELS, INSUFFICIENT, JUDGED,
                               LABELS, SEED, SPECTRUM, check, read_dataset, save_table, section)

# =============================================================================
# CONFIG
# =============================================================================
# Weighted agreement: how much of a disagreement counts (0 = agreement, 1 = full disagreement).
AMBIGUOUS_PENALTY = 0.5      # ambiguous_evidence vs lived_in / commercial
INSUFFICIENT_PENALTY = 1.0   # insufficient_evidence vs every other label
# (ambiguous penalty, insufficient penalty) pairs shown in the sensitivity table; (1.0, 1.0) = unweighted
SENSITIVITY = [(0.25, 1.0), (0.5, 1.0), (0.75, 1.0), (1.0, 1.0), (0.5, 0.75), (0.5, 0.5)]
N_BOOT = 5000  # bootstrap resamples for confidence intervals


# =============================================================================
# AGREEMENT METRICS (implemented from scratch; checked against statsmodels,
# the `krippendorff` package, scikit-learn and irrCAC)
# =============================================================================
def votes_matrix(wide, categories):
    """items x raters table of labels  ->  items x categories table of vote counts."""
    return np.array([[(row == c).sum() for c in categories] for _, row in wide.iterrows()])


def fleiss_kappa(counts):
    """Fleiss' kappa. counts: items x categories, every item rated by the same number of raters."""
    counts = np.asarray(counts, dtype=float)
    n = counts.sum(axis=1)[0]
    p_j = counts.sum(axis=0) / counts.sum()
    p_i = (np.square(counts).sum(axis=1) - n) / (n * (n - 1))
    p_e = np.square(p_j).sum()
    return np.nan if np.isclose(p_e, 1) else (p_i.mean() - p_e) / (1 - p_e)


def fleiss_per_category(counts):
    """Kappa for each category on its own ('how well do raters agree on category j vs the rest')."""
    counts = np.asarray(counts, dtype=float)
    N, _ = counts.shape
    n = counts.sum(axis=1)[0]
    p_j = counts.sum(axis=0) / counts.sum()
    num = (counts * (n - counts)).sum(axis=0)
    with np.errstate(divide="ignore", invalid="ignore"):
        return 1 - num / (N * n * (n - 1) * p_j * (1 - p_j))


def percent_agreement(counts):
    """Average share of agreeing rater pairs per item (the observed agreement P_o of Fleiss' kappa)."""
    counts = np.asarray(counts, dtype=float)
    n = counts.sum(axis=1)[0]
    return ((np.square(counts).sum(axis=1) - n) / (n * (n - 1))).mean()


def weight_matrix(ambiguous_penalty=None, insufficient_penalty=None):
    """
    Disagreement weights between the 4 labels, in LABELS order (0 = same label, 1 = full disagreement).
      lived_in vs commercial ................... 1.0

