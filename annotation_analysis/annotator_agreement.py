#!/usr/bin/env python3
"""
STEP 2 - Inter-annotator agreement
==================================

Input: consensus_shared_50.csv (created by 01_create_datasets.py). It holds the label and confidence that
each of the four annotators gave to the 50 pictures they ALL labelled. Nothing else is needed.

HEADLINE (weighted): Fleiss' kappa and Krippendorff's alpha with partial credit
    lived_in vs commercial ............................ full disagreement (1.0)
    ambiguous_evidence vs lived_in / commercial ....... AMBIGUOUS_PENALTY (0.5)
    insufficient_evidence vs any other label .......... INSUFFICIENT_PENALTY (0.5)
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
INSUFFICIENT_PENALTY = 0.5   # insufficient_evidence vs every other label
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
      ambiguous_evidence vs lived_in/commercial  ambiguous_penalty
      insufficient_evidence vs any other label .. insufficient_penalty (it is not on the lived_in-commercial scale)
    With both penalties at 1.0 this is the ordinary unweighted scheme.
    """
    ap = AMBIGUOUS_PENALTY if ambiguous_penalty is None else ambiguous_penalty
    ip = INSUFFICIENT_PENALTY if insufficient_penalty is None else insufficient_penalty
    W = np.zeros((len(LABELS), len(LABELS)))
    for i, a in enumerate(LABELS):
        for j, b in enumerate(LABELS):
            if a == b:
                continue
            W[i, j] = ip if INSUFFICIENT in (a, b) else (ap if AMBIGUOUS in (a, b) else 1.0)
    return W


def weighted_fleiss_kappa(counts, W):
    """
    Fleiss' kappa with partial credit (Fleiss/Cohen weighting generalised to many raters).
    W = disagreement weights (see weight_matrix); similarity = 1 - W. With W = 1 - identity
    this is exactly the ordinary Fleiss' kappa.
    """
    counts = np.asarray(counts, dtype=float)
    S = 1.0 - W
    r = counts.sum(axis=1)
    p_a = ((counts * (counts @ S.T - 1)).sum(axis=1) / (r * (r - 1))).mean()
    pi = counts.sum(axis=0) / counts.sum()
    p_e = pi @ S @ pi
    return np.nan if np.isclose(p_e, 1) else (p_a - p_e) / (1 - p_e)


def krippendorff_alpha(counts, level="nominal", delta2=None):
    """
    Krippendorff's alpha from an items x categories count table.
    Categories must be in their natural order for level='ordinal'.
    Pass `delta2` (a categories x categories matrix of disagreement weights) to use your own weights.
    Handles items rated by different numbers of raters (missing data).
    """
    counts = np.asarray(counts, dtype=float)
    k = counts.shape[1]
    n_u = counts.sum(axis=1)
    ok = n_u >= 2
    m, w = counts[ok], 1.0 / (n_u[ok] - 1)
    o = np.einsum("i,ik,il->kl", w, m, m) - np.diag((m * w[:, None]).sum(axis=0))  # coincidence matrix
    n_c = o.sum(axis=1)
    n_tot = n_c.sum()
    if delta2 is not None:
        d2 = np.asarray(delta2, dtype=float)
    elif level == "nominal":
        d2 = 1.0 - np.eye(k)
    elif level == "ordinal":
        d2 = np.zeros((k, k))
        for c in range(k):
            for g in range(c + 1, k):
                d2[c, g] = d2[g, c] = (n_c[c:g + 1].sum() - (n_c[c] + n_c[g]) / 2) ** 2
    else:
        raise ValueError(level)
    d_o = (o * d2).sum() / n_tot
    d_e = (np.outer(n_c, n_c) * d2).sum() / (n_tot * (n_tot - 1))
    return np.nan if d_e == 0 else 1 - d_o / d_e


def cohen_kappa(a, b, categories, W=None):
    """Cohen's kappa for two raters. W = disagreement weights (None = unweighted)."""
    cm = pd.crosstab(a, b).reindex(index=categories, columns=categories, fill_value=0).values / len(a)
    if W is None:
        W = 1.0 - np.eye(len(categories))
    d_obs = (W * cm).sum()
    d_exp = (W * np.outer(cm.sum(axis=1), cm.sum(axis=0))).sum()
    return np.nan if np.isclose(d_exp, 0) else 1 - d_obs / d_exp


def bootstrap_ci(func, counts, rng, n_boot=N_BOOT):
    """95% percentile CI, resampling *pictures* with replacement."""
    N = len(counts)
    vals = []
    for _ in range(n_boot):
        v = func(counts[rng.integers(0, N, N)])
        if not np.isnan(v):
            vals.append(v)
    return np.percentile(vals, [2.5, 97.5])


def landis_koch(k):
    """Rule-of-thumb wording (Landis & Koch, 1977). It is a convention, not a law."""
    for upper, word in [(0, "poor"), (0.20, "slight"), (0.40, "fair"), (0.60, "moderate"),
                        (0.80, "substantial"), (1.0, "almost perfect")]:
        if k <= upper:
            return word
    return "almost perfect"


# =============================================================================
# LOAD THE VOTES
# =============================================================================
def load_shared_votes(path):
    """Read consensus_shared_50.csv and return two pictures x annotators tables: labels and confidences."""
    section("1. LOAD THE VOTES OF THE 50 SHARED PICTURES")
    df = read_dataset(path)
    annotators = sorted(c[:-len("_label")] for c in df.columns if re.fullmatch(r"A\d+_label", c))
    check(len(annotators) == 4, f"four annotators found in {Path(path).name}: {annotators}")
    check(len(df) == 50 and df["id"].is_unique, "50 unique shared pictures")
    L = df.set_index("id")[[f"{a}_label" for a in annotators]]
    C = df.set_index("id")[[f"{a}_confidence" for a in annotators]]
    L.columns = C.columns = pd.Index(annotators, name="annotator")
    check(L.isin(LABELS).all().all(), "only the 4 allowed labels")
    check(C.isin(CONF_LEVELS).all().all(), "confidence is always 1, 2 or 3")
    ev = L.isin(EVIDENCE_LABELS).values
    check((C.values[ev] == EVIDENCE_CONFIDENCE).all(), f"evidence labels all have confidence {EVIDENCE_CONFIDENCE}")
    # fixed picture order (sorted by id text) so that the bootstrap results are reproducible
    return L.sort_index(), C.sort_index()


def agreement_analysis(L, C, out_dir):
    """L, C: pictures x annotators tables of labels and confidences (see load_shared_votes)."""
    section("2. INTER-ANNOTATOR AGREEMENT (50 pictures labelled by all 4 annotators)")
    tables_dir = plots_dir = out_dir
    rng = np.random.default_rng(SEED)
    annotators = list(L.columns)
    counts = votes_matrix(L, LABELS)
    n_pics = len(L)
    print(f"  {n_pics} pictures x {len(annotators)} annotators, labels: {LABELS}")

    W = weight_matrix()
    print("\n  Disagreement weights for the WEIGHTED scores (0 = same label, 1 = full disagreement):")
    print(pd.DataFrame(W, index=LABELS, columns=LABELS).round(2).to_string())

    rows = []

    def add(name, value, ci, note):
        rows.append({"metric": name, "value": value, "ci95_low": ci[0], "ci95_high": ci[1], "note": note})

    # ---- HEADLINE: weighted, all 4 labels --------------------------------------------
    kw = weighted_fleiss_kappa(counts, W)
    add("Fleiss' kappa, WEIGHTED (4 labels)", kw,
        bootstrap_ci(lambda c: weighted_fleiss_kappa(c, W), counts, rng), landis_koch(kw))
    aw = krippendorff_alpha(counts, delta2=W)
    add("Krippendorff's alpha, WEIGHTED (4 labels)", aw,
        bootstrap_ci(lambda c: krippendorff_alpha(c, delta2=W), counts, rng),
        "rule of thumb: >= .667 tentative, >= .80 good")

    # ---- REFERENCE: unweighted ---------------------------------------------------------
    k = fleiss_kappa(counts)
    add("Fleiss' kappa, unweighted (4 labels)", k, bootstrap_ci(fleiss_kappa, counts, rng), landis_koch(k))
    a = krippendorff_alpha(counts, "nominal")
    add("Krippendorff's alpha, unweighted (4 labels)", a,
        bootstrap_ci(lambda c: krippendorff_alpha(c, "nominal"), counts, rng), "every disagreement counts fully")
    po = percent_agreement(counts)
    add("Mean pairwise percent agreement (exact match)", po, bootstrap_ci(percent_agreement, counts, rng),
        "uncorrected for chance")

    # ---- DIAGNOSTIC A: do annotators agree on WHEN the evidence is insufficient? -------------------
    n_ins = (L == INSUFFICIENT).sum(axis=1).values
    c_a = np.stack([n_ins, len(annotators) - n_ins], axis=1)
    ka = fleiss_kappa(c_a)
    add("A. insufficient vs judged: Fleiss' kappa (2 categories)", ka,
        bootstrap_ci(fleiss_kappa, c_a, rng), f"{landis_koch(ka)}; judged = any other label")
    add("A. insufficient vs judged: Krippendorff's alpha", krippendorff_alpha(c_a),
        bootstrap_ci(krippendorff_alpha, c_a, rng), "same question, alpha version")

    # ---- DIAGNOSTIC B: agreement on the scale when annotators DO judge ------------------------
    c_b = votes_matrix(L, SPECTRUM)                      # insufficient_evidence ratings are simply not counted
    idx_s = [LABELS.index(x) for x in SPECTRUM]
    W_s = W[np.ix_(idx_s, idx_s)]
    n_b = int((c_b.sum(axis=1) >= 2).sum())
    add("B. scale only (insufficient = missing): Krippendorff's alpha, WEIGHTED", krippendorff_alpha(c_b, delta2=W_s),
        bootstrap_ci(lambda c: krippendorff_alpha(c, delta2=W_s), c_b, rng),
        f"{n_b} of {n_pics} pictures have >= 2 judged ratings")
    add("B. scale only (insufficient = missing): Krippendorff's alpha, unweighted", krippendorff_alpha(c_b),
        bootstrap_ci(krippendorff_alpha, c_b, rng), "lived_in / ambiguous_evidence / commercial")

    # ---- CONFIDENCE: only lived_in / commercial ratings carry information --------------------------
    judged_mask = L.isin(JUDGED)
    c_c = np.array([[int(((C.loc[p] == lv) & judged_mask.loc[p]).sum()) for lv in CONF_LEVELS] for p in L.index])
    n_c = int((c_c.sum(axis=1) >= 2).sum())
    add("Confidence (lived_in/commercial ratings only): Krippendorff's alpha, ordinal",
        krippendorff_alpha(c_c, "ordinal"), bootstrap_ci(lambda c: krippendorff_alpha(c, "ordinal"), c_c, rng),
        f"{n_c} of {n_pics} pictures have >= 2 such ratings; evidence labels are fixed at 3")

    summary = pd.DataFrame(rows)
    print("\n  Agreement scores (95% bootstrap CI over pictures):")
    print(summary.round(3).to_string(index=False))
    save_table(summary, "agreement_summary", tables_dir, index=False)

    # ---- how much do the chosen penalties matter? --------------------------------------------------
    sens = pd.DataFrame([{
        "ambiguous_penalty": ap, "insufficient_penalty": ip,
        "fleiss_kappa_weighted": weighted_fleiss_kappa(counts, weight_matrix(ap, ip)),
        "alpha_weighted": krippendorff_alpha(counts, delta2=weight_matrix(ap, ip)),
        "comment": ("agreed default" if (ap, ip) == (AMBIGUOUS_PENALTY, INSUFFICIENT_PENALTY)
                    else "= unweighted" if (ap, ip) == (1.0, 1.0) else ""),
    } for ap, ip in SENSITIVITY])
    print("\n  Sensitivity to the penalty sizes:")
    print(sens.round(3).to_string(index=False))
    save_table(sens, "agreement_weight_sensitivity", tables_dir, index=False)

    # ---- unanimity ---------------------------------------------------------------
    top = counts.max(axis=1)
    print(f"\n  All 4 agree: {(top == 4).sum()}/{n_pics} | at least 3 of 4 agree: {(top >= 3).sum()}/{n_pics} "
          f"| no majority (2-2, 2-1-1 or 1-1-1-1): {(top <= 2).sum()}/{n_pics}")

    # ---- per-label -------------------------------------------------------------------
    pc = pd.DataFrame({
        "label": LABELS,
        "kappa_vs_rest": fleiss_per_category(counts),
        "share_of_all_votes": counts.sum(axis=0) / counts.sum(),
    }).set_index("label")
    print("\n  Per-label Fleiss' kappa, unweighted (which label do annotators agree on best?):")
    print(pc.round(3).to_string())
    save_table(pc, "agreement_per_category", tables_dir)

    # ---- pairwise Cohen's kappa -----------------------------------------------------
    kap = pd.DataFrame(np.eye(len(annotators)), index=annotators, columns=annotators)
    kapw, pa = kap.copy(), kap.copy()
    for x, y in itertools.combinations(annotators, 2):
        kap.loc[x, y] = kap.loc[y, x] = cohen_kappa(L[x], L[y], LABELS)
        kapw.loc[x, y] = kapw.loc[y, x] = cohen_kappa(L[x], L[y], LABELS, W)
        pa.loc[x, y] = pa.loc[y, x] = (L[x] == L[y]).mean()
    pair = pd.DataFrame(
        [{"pair": f"{x}-{y}", "cohen_kappa_unweighted": kap.loc[x, y], "cohen_kappa_weighted": kapw.loc[x, y],
          "percent_agreement": pa.loc[x, y]} for x, y in itertools.combinations(annotators, 2)])
    print("\n  Pairwise agreement:")
    print(pair.round(3).to_string(index=False))
    save_table(pair, "agreement_pairwise", tables_dir, index=False)

    # ---- leave-one-out ---------------------------------------------------------------
    loo = []
    for drop in annotators:
        rest = [x for x in annotators if x != drop]
        c3 = votes_matrix(L[rest], LABELS)
        loo.append({"dropped": drop,
                    "fleiss_unweighted": fleiss_kappa(c3), "alpha_unweighted": krippendorff_alpha(c3),
                    "fleiss_weighted": weighted_fleiss_kappa(c3, W), "alpha_weighted": krippendorff_alpha(c3, delta2=W)})
    loo = pd.DataFrame(loo)
    print("\n  Leave-one-annotator-out (is one annotator pulling agreement down?):")
    print(loo.round(3).to_string(index=False))
    save_table(loo, "agreement_leave_one_out", tables_dir, index=False)

    # ---- how each annotator used the labels on the shared pictures ---------------------
    use = L.apply(lambda col: col.value_counts()).reindex(LABELS).fillna(0).astype(int).T
    print("\n  Label use on the 50 shared pictures, per annotator:")
    print(use.to_string())
    save_table(use, "shared50_label_use_by_annotator", tables_dir)

    # ---- plot: pairwise kappa heatmaps (unweighted vs weighted) -------------------------
    fig, axes = plt.subplots(1, 2, figsize=(9.2, 4.2))
    for ax, mat, title in [(axes[0], kap, "Unweighted"),
                           (axes[1], kapw, f"Weighted (ambiguous {AMBIGUOUS_PENALTY}, insufficient {INSUFFICIENT_PENALTY})")]:
        im = ax.imshow(mat.values, vmin=0, vmax=1, cmap="Blues")
        ax.set_xticks(range(len(annotators)), annotators)
        ax.set_yticks(range(len(annotators)), annotators)
        for i in range(len(annotators)):
            for j in range(len(annotators)):
                ax.text(j, i, "" if i == j else f"{mat.values[i, j]:.2f}", ha="center", va="center",
                        color="white" if mat.values[i, j] > 0.6 else "black")
        ax.set_title(f"{title}\nPairwise Cohen's kappa (50 shared pictures)", fontsize=10)
    fig.colorbar(im, ax=axes, shrink=0.8)
    fig.savefig(plots_dir / "fig_agreement_pairwise_kappa.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


# =============================================================================
# MAIN
# =============================================================================
def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", default="datasets/consensus_shared_50.csv",
                        help="consensus_shared_50.csv created by 01_create_datasets.py")
    parser.add_argument("--out-dir", default="results/agreement", help="folder for the agreement tables and plot")
    args = parser.parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 30)

    L, C = load_shared_votes(Path(args.input))
    agreement_analysis(L, C, out_dir)

    section("DONE - step 2")
    print(f"  Tables and plot: {out_dir}")


if __name__ == "__main__":
    main()
