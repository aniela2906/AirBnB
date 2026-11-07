"""
description_nlp.py - helpers for the analysis of the scraped listing descriptions
(used by descriptions_analysis.ipynb; keep both files in the same folder).

  loading / cleaning ... load_descriptions, clean_text, strip_headings, normalize_terms, detect_language
  style features ....... compute_style_features, STYLE_COLS, FEATURE_DESCRIPTIONS, LEXICONS, pretty
  descriptive tables ... label_profile
  statistics ........... feature_effects, word_association, top_terms_table
  models ............... make_models, run_all_experiments, format_summary, auc_with_ci, top_text_coefficients
  plots ................ plot_feature_effects, plot_top_terms, plot_model_auc
  embeddings ........... embed_texts

Requires: pandas, numpy, scipy, scikit-learn, matplotlib, langdetect.  Optional: sentence-transformers.
"""
import re

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.stats import rankdata
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

# ============================================================================ loading / cleaning
# Airbnb shows these headings when a host filled in the structured fields. They are not the
# host's words, so they are removed from the text (but counted in the feature n_sections).
SECTION_HEADINGS = {
    'the space', 'guest access', 'other things to note', 'during your stay', 'the neighborhood',
    'the neighbourhood', 'getting around', 'interaction with guests',
}
# Tokens for the term analyses: the word 'i', or 2+ letters (optionally with an apostrophe part:
# don't, i'm -> i). One-letter leftovers such as the 'm' of '40 m2' are NOT tokens.
TOKEN_PATTERN = r"(?u)\b(?:i|[^\W\d_]{2,}(?:'[^\W\d_]+)?)\b"
# Words for the style features (counts words, so it also counts one-letter words like 'a')
WORD_RE = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)?")

# Copenhagen place names are removed before the term analyses: they tell us WHERE a listing is,
# not HOW it is described (e.g. 'Norrebro' would otherwise show up as a 'lived-in word').
PLACE_NAMES = [
    'n\u00f8rrebro', 'norrebro', 'vesterbro', '\u00f8sterbro', 'osterbro', 'frederiksberg', 'amager',
    'christianshavn', 'nordhavn', 'valby', 'islands brygge', 'nyhavn', 'tivoli', 'str\u00f8get', 'stroget',
    'copenhagen', 'k\u00f8benhavn', 'kobenhavn', 'indre by', 'kastrup', 'sydhavn', '\u00f8restad', 'orestad',
    'br\u00f8nsh\u00f8j', 'nordvest', 'refshale\u00f8en', 'kongens nytorv', 'r\u00e5dhuspladsen', 'rosenborg',
    'amalienborg', 'christiania', 'dronningens tv\u00e6rgade', 'fisketorvet',
]
PLACE_RE = re.compile(r'\b(?:' + '|'.join(re.escape(p) for p in sorted(PLACE_NAMES, key=len, reverse=True)) + r')\b',
                      re.I)
# multi-word expressions that belong together become one token (otherwise 'check' and 'in' are separate)
_COMPOUNDS = [
    (re.compile(r'\bself[- ]?check[- ]?in\b', re.I), ' selfcheckin '),
    (re.compile(r'\bcheck[- ]?in\b', re.I), ' checkin '),
    (re.compile(r'\bcheck[- ]?out\b', re.I), ' checkout '),
    (re.compile(r'\bwi[- ]?fi\b', re.I), ' wifi '),
    (re.compile(r'\bair[- ]?con(?:ditioning)?\b', re.I), ' airconditioning '),
]


def load_descriptions(path):
    """descriptions_full.jsonl -> DataFrame(id, description_full): last record per id, status 'ok' only."""
    d = pd.read_json(path, lines=True, dtype=False)
    d['id'] = d['id'].astype(str)
    d = d.drop_duplicates('id', keep='last')
    n_all = len(d)
    d = d[(d['status'] == 'ok') & (d['description_full'].fillna('').str.strip() != '')]
    print(f'{n_all} listings in the scrape file, {len(d)} with status ok and a non-empty description')
    return d[['id', 'description_full']].reset_index(drop=True)


def clean_text(t):
    """Normalise quotes and whitespace (the scraped text has no HTML)."""
    t = (t or '').replace('\r', '')
    for a, b in (('\u2019', "'"), ('\u2018', "'"), ('\u201c', '"'), ('\u201d', '"')):
        t = t.replace(a, b)
    t = re.sub(r'[ \t\u00a0]+', ' ', t)
    t = re.sub(r'\n{3,}', '\n\n', t)
    return t.strip()


def strip_headings(t):
    """Remove the Airbnb section headings (see SECTION_HEADINGS) from a cleaned text."""
    kept = [ln for ln in t.split('\n') if ln.strip().lower() not in SECTION_HEADINGS]
    return re.sub(r'\n{3,}', '\n\n', '\n'.join(kept)).strip()


def normalize_terms(text):
    """Text for the term analyses (word associations, TF-IDF): fixed expressions become one token
    (check in -> checkin, wi-fi -> wifi) and Copenhagen place names are removed."""
    for pat, rep in _COMPOUNDS:
        text = pat.sub(rep, text)
    text = PLACE_RE.sub(' ', text)
    return re.sub(r'[ \t]+', ' ', text).strip()


def detect_language(text):
    """ISO language code of a text (deterministic: langdetect with a fixed seed), or 'unknown'."""
    try:
        from langdetect import DetectorFactory, detect
    except ImportError:
        raise ImportError('Please install langdetect:  pip install langdetect')
    DetectorFactory.seed = 0
    try:
        return detect(text[:1500])
    except Exception:
        return 'unknown'


# ============================================================================ style features
# Small hand-made lexicons (regular expressions, case-insensitive, whole words).
# They only work for English text.
LEXICONS = {
    'personal_life': [
        r'family', r'son', r'daughter', r'kids?', r'child(?:ren)?', r'wife', r'husband', r'partner',
        r'boyfriend', r'girlfriend', r'dog', r'cat',
        r"my (?:home|place|flat|apartment|room|neighbou?rhood)",
        r'(?:i|we) (?:live|love|work)',
        r"when i(?:'m| am) (?:away|travelling|traveling|abroad|not here)",
    ],
    'host_presence': [
        r'(?:i|we) (?:live|stay|sleep) (?:here|there|upstairs|downstairs|next door)',
        r"i(?:'ll|'m| will be| am) (?:here|around|home|available|nearby)",
        r'shar(?:e|ing) (?:the|my|our) (?:apartment|flat|home|place|kitchen|bathroom)',
        r'living with', r'your host', r'co-?habitation',
    ],
    'checkin_logistics': [
        r'self[- ]?check[- ]?in', r'key ?box', r'lock ?box', r'key safe', r'smart ?lock', r'key ?pad',
        r'door code', r'reception', r'concierge', r'24/7', r'24 ?(?:h|hours?)', r'late check[- ]?in',
        r'check[- ]?in (?:is|from|after|between|time)',
    ],
    'cleaning_linen': [
        r'cleaning', r'cleaned', r'cleaners?', r'housekeeping', r'laundry', r'linens?', r'towels?',
    ],
    'business_travel': [
        r'business', r'corporate', r'compan(?:y|ies)', r'long[- ]?term', r'short[- ]?term',
        r'relocat\w*', r'work trips?', r'professionals?', r'expats?',
    ],
    'hotel_words': [r'hotel', r'hostel', r'suites?', r'serviced', r'apart-?hotel', r'bookings?'],
    'amenity_marketing': [
        r'modern', r'stylish', r'brand[- ]new', r'newly (?:renovated|refurbished|furnished|built)',
        r'fully (?:equipped|furnished)', r'luxur\w*', r'high[- ]?speed', r'netflix', r'smart ?tv',
        r'design\w*', r'spacious', r'state[- ]of[- ]the[- ]art', r'perfect (?:for|base)',
    ],
    'location_transport': [
        r'minutes?', r'mins?', r'walking distance', r'walk', r'metro', r'station', r'airport',
        r'central(?:ly)?', r'located', r'close to', r'near(?:by)?', r'tivoli', r'nyhavn', r'str[\u00f8o]get',
    ],
    'rules_policies': [
        r'no (?:smoking|parties|pets|noise)', r'deposit', r'cancell?ation', r'house rules?',
        r'quiet hours', r'please', r'must', r'not allowed', r'fee',
    ],
}
LEX_PATTERNS = {name: re.compile(r'\b(?:' + '|'.join(items) + r')\b', re.I) for name, items in LEXICONS.items()}

FIRST_SG = {'i', 'me', 'my', 'mine', 'myself', "i'm", "i'll", "i've", "i'd"}
FIRST_PL = {'we', 'us', 'our', 'ours', 'ourselves', "we're", "we'll", "we've", "we'd"}
SECOND = {'you', 'your', 'yours', 'yourself', "you'll", "you're", "you've", "you'd"}
EMOJI_RE = re.compile('[\U0001F300-\U0001FAFF\u2600-\u27BF]')
BULLET_RE = re.compile(r'^\s*(?:[-*\u2022\u00b7\u25aa\u25ba\u2713\u2714]|\d+[.)])\s+')
CONTACT_RE = re.compile(r'(?:@\w+\.\w+|https?://|www\.|\+?\d[\d ()-]{7,}\d)')

BASE_COLS = [
    'n_chars', 'n_words', 'n_sentences', 'n_paragraphs', 'n_sections', 'avg_word_len', 'avg_sentence_len',
    'exclam_per_100w', 'caps_word_share', 'digit_share', 'n_emoji', 'n_bullet_lines', 'has_contact_info',
    'first_person_sg_per_100w', 'first_person_pl_per_100w', 'second_person_per_100w',
]
STYLE_COLS = BASE_COLS + [f'{name}_per_100w' for name in LEXICONS]

PRETTY = {
    'n_chars': 'length (characters)', 'n_words': 'length (words)', 'n_sentences': 'number of sentences',
    'n_paragraphs': 'number of paragraphs', 'n_sections': 'Airbnb sections filled in',
    'avg_word_len': 'average word length', 'avg_sentence_len': 'average sentence length',
    'exclam_per_100w': 'exclamation marks', 'caps_word_share': 'ALL-CAPS words', 'digit_share': 'digits',
    'n_emoji': 'emoji', 'n_bullet_lines': 'bullet-list lines', 'has_contact_info': 'phone / e-mail / link',
    'first_person_sg_per_100w': 'I / my', 'first_person_pl_per_100w': 'we / our',
    'second_person_per_100w': 'you / your', 'personal_life_per_100w': 'personal-life words',
    'host_presence_per_100w': 'host-is-present words', 'checkin_logistics_per_100w': 'check-in logistics words',
    'cleaning_linen_per_100w': 'cleaning / linen words', 'business_travel_per_100w': 'business-travel words',
    'hotel_words_per_100w': 'hotel words', 'amenity_marketing_per_100w': 'marketing / amenity words',
    'location_transport_per_100w': 'location / transport words', 'rules_policies_per_100w': 'rules / policy words',
}


def pretty(name):
    """Readable label of a feature column."""
    return PRETTY.get(name, name)


FEATURE_DESCRIPTIONS = {
    'n_chars': 'Characters in the description (section headings removed)',
    'n_words': 'Words',
    'n_sentences': 'Sentences',
    'n_paragraphs': 'Paragraphs (blocks separated by a blank line)',
    'n_sections': 'Number of Airbnb section headings (The space, Guest access, ...): structured fields were filled in',
    'avg_word_len': 'Mean word length in characters',
    'avg_sentence_len': 'Mean sentence length in words',
    'exclam_per_100w': 'Exclamation marks per 100 words',
    'caps_word_share': 'Share of words written in ALL CAPS (3+ letters)',
    'digit_share': 'Share of characters that are digits',
    'n_emoji': 'Number of emoji / symbols',
    'n_bullet_lines': 'Lines that start like a list item (-, *, bullet, 1.)',
    'has_contact_info': '1 if the text contains a phone number, e-mail address or URL',
    'first_person_sg_per_100w': 'I / me / my / mine per 100 words (personal voice)',
    'first_person_pl_per_100w': 'we / us / our per 100 words',
    'second_person_per_100w': 'you / your per 100 words (addressing the guest)',
}
for _name in LEXICONS:
    FEATURE_DESCRIPTIONS[f'{_name}_per_100w'] = (
        f'Matches per 100 words of the {_name} word list (see LEXICONS in description_nlp.py)')

PREVALENCE_COLS = [c for c in STYLE_COLS if c.endswith('_per_100w')] + [
    'caps_word_share', 'n_bullet_lines', 'n_emoji', 'has_contact_info']


def compute_style_features(texts):
    """Interpretable features of raw descriptions (iterable of str) -> DataFrame[STYLE_COLS]."""
    rows = []
    for raw in texts:
        t = clean_text(raw)
        n_sections = sum(ln.strip().lower() in SECTION_HEADINGS for ln in t.split('\n'))
        body = strip_headings(t)
        words = WORD_RE.findall(body)
        lw = [w.lower() for w in words]
        n_w = max(len(words), 1)
        sentences = [s for s in re.split(r'[.!?]+(?:\s|$)', body) if s.strip()]
        paragraphs = [p for p in body.split('\n\n') if p.strip()]
        lines = [ln for ln in body.split('\n') if ln.strip()]
        row = {
            'n_chars': len(body),
            'n_words': len(words),
            'n_sentences': len(sentences),
            'n_paragraphs': len(paragraphs),
            'n_sections': n_sections,
            'avg_word_len': float(np.mean([len(w) for w in words])) if words else 0.0,
            'avg_sentence_len': len(words) / max(len(sentences), 1),
            'exclam_per_100w': 100 * body.count('!') / n_w,
            'caps_word_share': sum(w.isupper() and len(w) >= 3 for w in words) / n_w,
            'digit_share': sum(c.isdigit() for c in body) / max(len(body), 1),
            'n_emoji': len(EMOJI_RE.findall(body)),
            'n_bullet_lines': sum(bool(BULLET_RE.match(ln)) for ln in lines),
            'has_contact_info': int(bool(CONTACT_RE.search(body))),
            'first_person_sg_per_100w': 100 * sum(w in FIRST_SG for w in lw) / n_w,
            'first_person_pl_per_100w': 100 * sum(w in FIRST_PL for w in lw) / n_w,
            'second_person_per_100w': 100 * sum(w in SECOND for w in lw) / n_w,
        }
        for name, pat in LEX_PATTERNS.items():
            row[f'{name}_per_100w'] = 100 * len(pat.findall(body)) / n_w
        rows.append(row)
    return pd.DataFrame(rows, columns=STYLE_COLS)


# ============================================================================ descriptive tables
def label_profile(df, label_col, order):
    """Two small tables per label (columns follow `order`):
    1) typical size / structure of the description (medians),
    2) share (%) of descriptions that use each feature / word list at least once."""
    g = df.groupby(label_col)
    n = g.size().reindex(order)
    size = g[['n_words', 'n_paragraphs', 'n_sections']].median().reindex(order).T
    size.index = [pretty(c) for c in size.index]
    size.columns = [f'{c} (n={n[c]})' for c in order]
    prev = (df[PREVALENCE_COLS] > 0).groupby(df[label_col]).mean().reindex(order).T * 100
    prev.index = [pretty(c) for c in prev.index]
    prev.columns = size.columns
    return size.round(1), prev.round(0)


# ============================================================================ statistics
def _auc_matrix(X, y):
    """AUC of every column of X (n x p) for binary y (1 = positive). Ties get average ranks."""
    n_pos = int(y.sum())
    n_neg = len(y) - n_pos
    ranks = np.apply_along_axis(rankdata, 0, X)
    return (ranks[y == 1].sum(axis=0) - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg)


def feature_effects(features, y, groups, n_boot=1000, seed=0):
    """Effect size of each feature: AUC for 'positive vs negative' (0.5 = no difference, >0.5 = higher
    in the positive class). The 95% interval comes from a CLUSTER bootstrap that resamples whole hosts,
    because listings of the same host are not independent."""
    X = features.to_numpy(float)
    y = np.asarray(y, dtype=int)
    groups = np.asarray(groups)
    auc = _auc_matrix(X, y)
    rng = np.random.default_rng(seed)
    uniq = np.unique(groups)
    idx_by = {g: np.where(groups == g)[0] for g in uniq}
    boots = []
    for _ in range(n_boot):
        pick = rng.choice(uniq, size=len(uniq), replace=True)
        idx = np.concatenate([idx_by[g] for g in pick])
        yb = y[idx]
        if yb.min() == yb.max():
            continue
        boots.append(_auc_matrix(X[idx], yb))
    lo, hi = np.percentile(np.array(boots), [2.5, 97.5], axis=0)
    out = pd.DataFrame({'feature': list(features.columns), 'auc': auc, 'ci_low': lo, 'ci_high': hi})
    out['ci_excludes_chance'] = (out['ci_low'] > 0.5) | (out['ci_high'] < 0.5)
    out['effect'] = (out['auc'] - 0.5).abs()
    return out.sort_values('effect', ascending=False).reset_index(drop=True)


def binary_aggregate(X, keys):
    """Collapse the rows of a sparse 0/1 matrix that share a key (a term counts once per key)."""
    uniq, inv = np.unique(keys, return_inverse=True)
    G = sparse.csr_matrix((np.ones(len(keys)), (inv, np.arange(len(keys)))), shape=(len(uniq), len(keys)))
    A = (G @ X).tocsr()
    A.data = np.ones_like(A.data)
    return A, uniq


def presence_log_odds_z(c_a, n_a, c_b, n_b, prior_strength=4.0):
    """Smoothed log-odds ratio (as a z-score) of a word being USED by a unit (host) of group A vs group B.
    c_* = number of units that use the word, n_* = number of units. The shrinkage prior pulls rare words
    towards the pooled usage rate (prior_strength = number of pseudo-units). Positive = more typical of A.
    Unlike a comparison of relative word frequencies, this does not depend on how long the texts are."""
    p = np.clip((c_a + c_b) / (n_a + n_b), 0.02, 0.98)
    pa, pb = prior_strength * p, prior_strength * (1 - p)
    la = np.log((c_a + pa) / (n_a - c_a + pb))
    lb = np.log((c_b + pa) / (n_b - c_b + pb))
    var = 1.0 / (c_a + pa) + 1.0 / (n_a - c_a + pb) + 1.0 / (c_b + pa) + 1.0 / (n_b - c_b + pb)
    return (la - lb) / np.sqrt(var)


_KEEP = {'i', 'me', 'my', 'mine', 'myself', 'we', 'us', 'our', 'ours', 'you', 'your', 'yours',
         'not', 'no', 'nor', 'never', 'without', 'cannot', 'nothing'}
FUNCTION_WORDS = set(ENGLISH_STOP_WORDS) - _KEEP


def _is_clean_term(term):
    """A term is shown only if it starts and ends with a content word: 'balcony' and 'private bathroom'
    yes; 'the', 'of the', 'where you', 'includes a' no."""
    toks = term.split()
    return toks[0] not in FUNCTION_WORDS and toks[-1] not in FUNCTION_WORDS


def _contains(long, short):
    n = len(short)
    return any(long[i:i + n] == short for i in range(len(long) - n + 1))


def _top_non_overlapping(frame, sort_col, ascending, k):
    """Top k rows by sort_col where no term contains, or is contained in, a better-ranked term
    (so 'building' and 'the building' do not both appear)."""
    ranked = frame.sort_values(sort_col, ascending=ascending)
    kept_idx, kept_tokens = [], []
    for idx, term in zip(ranked.index, ranked['term']):
        toks = term.split()
        if any(_contains(toks, o) or _contains(o, toks) for o in kept_tokens):
            continue
        kept_idx.append(idx)
        kept_tokens.append(toks)
        if len(kept_idx) == k:
            break
    return ranked.loc[kept_idx]


def word_association(texts, labels, host_ids, pos, neg, unit='host', min_df=5, ngram_range=(1, 2),
                     prior_strength=4.0):
    from sklearn.feature_extraction.text import CountVectorizer
    texts = np.asarray(texts, dtype=object)
    labels = np.asarray(labels)
    host_ids = np.asarray(host_ids).astype(str)
    keep = np.isin(labels, [pos, neg])
    texts, labels, host_ids = texts[keep], labels[keep], host_ids[keep]
    cv = CountVectorizer(ngram_range=ngram_range, min_df=min_df, binary=True, token_pattern=TOKEN_PATTERN)
    X = cv.fit_transform(texts).tocsr()
    if unit == 'host':
        keys = np.array([f'{h}|{l}' for h, l in zip(host_ids, labels)])
        X, uniq = binary_aggregate(X, keys)
        unit_labels = np.array([k.rsplit('|', 1)[1] for k in uniq])
    else:
        unit_labels = labels
    n_pos, n_neg = int((unit_labels == pos).sum()), int((unit_labels == neg).sum())
    c_pos = np.asarray(X[unit_labels == pos].sum(axis=0)).ravel()
    c_neg = np.asarray(X[unit_labels == neg].sum(axis=0)).ravel()
    out = pd.DataFrame({
        'term': cv.get_feature_names_out(),
        'z': presence_log_odds_z(c_pos, n_pos, c_neg, n_neg, prior_strength),
        'n_pos': c_pos.astype(int), 'n_neg': c_neg.astype(int),
        'share_pos': c_pos / n_pos, 'share_neg': c_neg / n_neg,
    })
    out = out[[_is_clean_term(t) for t in out['term']]].reset_index(drop=True)
    print(f'{n_pos} {unit}s with label {pos}, {n_neg} {unit}s with label {neg}; '
          f'{len(out)} terms used by at least {min_df} listings')
    return out


def top_terms_table(assoc, k=15, pos_name='commercial', neg_name='lived-in'):
    """The k strongest terms of each side with the share (%) of hosts of each group that use them."""
    top_pos = _top_non_overlapping(assoc, 'z', False, k).reset_index(drop=True)
    top_neg = _top_non_overlapping(assoc, 'z', True, k).reset_index(drop=True)

    def block(d):
        return pd.DataFrame({'term': d['term'], f'% {pos_name} hosts': (100 * d['share_pos']).round(0),
                             f'% {neg_name} hosts': (100 * d['share_neg']).round(0)})

    return pd.concat({f'more typical of {pos_name.upper()}': block(top_pos),
                      f'more typical of {neg_name.upper()}': block(top_neg)}, axis=1)


# ============================================================================ models
def make_models(style_cols):
    """The competing models. Input: a DataFrame with the columns text and the style columns.
    Everything (TF-IDF, scaling, ...) is fitted inside each training fold, so there is no leakage."""
    from sklearn.compose import ColumnTransformer
    from sklearn.dummy import DummyClassifier
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    def lr():
        return LogisticRegression(max_iter=3000, class_weight='balanced')

    def tfidf():
        return TfidfVectorizer(ngram_range=(1, 2), min_df=3, sublinear_tf=True, token_pattern=TOKEN_PATTERN)

    grid = {'clf__C': [0.1, 1.0, 10.0]}
    style_cols = list(style_cols)
    return {
        'majority class': (Pipeline([
            ('prep', ColumnTransformer([('keep', 'passthrough', ['text'])])),
            ('clf', DummyClassifier(strategy='prior'))]), None),
        'TF-IDF text': (Pipeline([
            ('prep', ColumnTransformer([('tfidf', tfidf(), 'text')])),
            ('clf', lr())]), grid),
        'style features': (Pipeline([
            ('prep', ColumnTransformer([('num', StandardScaler(), style_cols)])),
            ('clf', lr())]), grid),
        'text + style': (Pipeline([
            ('prep', ColumnTransformer([('tfidf', tfidf(), 'text'), ('num', StandardScaler(), style_cols)])),
            ('clf', lr())]), grid),
    }


def _repeated_grouped_cv(pipe, X, y, groups, param_grid, pos_label, n_splits, n_repeats, seed):
    """Repeated, stratified, HOST-GROUPED cross-validation (all listings of a host are in the same fold).
    The regularisation C is tuned in an inner grouped CV on the training part only (nested CV).
    Returns (scores per repeat, out-of-fold P(pos_label) of the first repeat)."""
    from sklearn.base import clone
    from sklearn.metrics import balanced_accuracy_score, f1_score, roc_auc_score
    from sklearn.model_selection import GridSearchCV, StratifiedGroupKFold

    classes = list(np.unique(y))
    rows, first_proba = [], None
    for rep in range(n_repeats):
        outer = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=seed + rep)
        pred = np.empty(len(y), dtype=object)
        proba = np.full((len(y), len(classes)), np.nan)
        for tr, te in outer.split(X, y, groups):
            if param_grid:
                inner = StratifiedGroupKFold(n_splits=3, shuffle=True, random_state=seed + rep)
                est = GridSearchCV(clone(pipe), param_grid, cv=inner, scoring='f1_macro')
                est.fit(X.iloc[tr], y[tr], groups=groups[tr])
            else:
                est = clone(pipe).fit(X.iloc[tr], y[tr])
            pred[te] = est.predict(X.iloc[te])
            cols = [classes.index(c) for c in est.classes_]
            proba[np.ix_(te, cols)] = est.predict_proba(X.iloc[te])
        pred = pred.astype(str)
        p_pos = proba[:, classes.index(pos_label)]
        rows.append({'repeat': rep,
                     'roc_auc': roc_auc_score(y == pos_label, p_pos),
                     'macro_f1': f1_score(y, pred, average='macro'),
                     'balanced_accuracy': balanced_accuracy_score(y, pred)})
        if first_proba is None:
            first_proba = p_pos
    return pd.DataFrame(rows), first_proba


def run_all_experiments(df, label_col, lived, comm, style_cols, text_col='text', n_repeats=3, seed=42,
                        n_splits=5):
    """Commercial vs lived-in with every model of make_models (host-grouped nested CV, repeated).
    df needs the columns text_col, host_id, label_col and the style columns; other labels are
    ignored. Returns (scores per model and repeat, {model: out-of-fold results of the first repeat})."""
    df = df[df[label_col].isin([lived, comm])].reset_index(drop=True)
    X = df[[text_col] + list(style_cols)].rename(columns={text_col: 'text'})
    y = df[label_col].astype(str).to_numpy()
    g = df['host_id'].to_numpy()
    print(f'n={len(df)}, classes={pd.Series(y).value_counts().to_dict()}, hosts={len(np.unique(g))}')
    raw, preds = [], {}
    for name, (pipe, grid) in make_models(style_cols).items():
        scores, proba = _repeated_grouped_cv(pipe, X, y, g, grid, comm, n_splits, n_repeats, seed)
        scores.insert(0, 'model', name)
        raw.append(scores)
        preds[name] = {'y': y, 'proba': proba, 'groups': g}
    return pd.concat(raw, ignore_index=True), preds


def format_summary(raw):
    """Compact results table: mean +- standard deviation over the cross-validation repeats.
    The sd only reflects how the data were split, not how much the result would change with other listings
    (see auc_with_ci for that)."""
    metrics = [c for c in ['roc_auc', 'macro_f1', 'balanced_accuracy'] if c in raw.columns]
    g = raw.groupby('model', sort=False)[metrics]
    m, s = g.mean(), g.std().fillna(0)
    return m.round(2).astype(str) + ' \u00b1 ' + s.round(2).astype(str)


def auc_with_ci(preds, pos_label, n_boot=1000, seed=0):
    """ROC-AUC of every model with a 95% interval from a bootstrap that resamples whole hosts, computed from
    the out-of-fold probabilities (first CV repeat). This interval is the honest measure of uncertainty."""
    from sklearn.metrics import roc_auc_score
    rng = np.random.default_rng(seed)
    rows = {}
    for name, d in preds.items():
        y = (d['y'] == pos_label).astype(int)
        p, g = d['proba'], d['groups']
        uniq = np.unique(g)
        idx_by = {u: np.where(g == u)[0] for u in uniq}
        boots = []
        for _ in range(n_boot):
            idx = np.concatenate([idx_by[u] for u in rng.choice(uniq, size=len(uniq), replace=True)])
            if y[idx].min() == y[idx].max():
                continue
            boots.append(roc_auc_score(y[idx], p[idx]))
        lo, hi = np.percentile(boots, [2.5, 97.5])
        rows[name] = {'ROC-AUC': round(roc_auc_score(y, p), 2), '95% interval': f'{lo:.2f} to {hi:.2f}'}
    return pd.DataFrame(rows).T


def top_text_coefficients(texts, y_bin, k=15, C=1.0):
    """Fit TF-IDF + logistic regression on ALL given texts (y_bin: 1 = commercial) and return the k terms
    pushing most towards commercial and the k pushing most towards lived-in (clean terms only, no overlaps).
    For interpretation only; the honest performance estimate is the cross-validated one."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    tf = TfidfVectorizer(ngram_range=(1, 2), min_df=3, sublinear_tf=True, token_pattern=TOKEN_PATTERN)
    X = tf.fit_transform(texts)
    clf = LogisticRegression(C=C, class_weight='balanced', max_iter=3000).fit(X, y_bin)
    table = pd.DataFrame({'term': tf.get_feature_names_out(), 'coef': clf.coef_[0]})
    table = table[[_is_clean_term(t) for t in table['term']]]
    comm = _top_non_overlapping(table, 'coef', False, k).reset_index(drop=True)
    lived = _top_non_overlapping(table, 'coef', True, k).reset_index(drop=True)
    return comm, lived


# ============================================================================ plots
def plot_feature_effects(effects, top=12, save=None):
    """Forest plot of the `top` strongest features. effects: feature_effects(...).set_index('feature').
    Blue = higher in commercial descriptions, orange = higher in lived-in descriptions; the whisker is the
    95% host-cluster bootstrap interval; a whisker that crosses the dashed line (0.5) is not distinguishable
    from no difference."""
    import matplotlib.pyplot as plt
    e = effects.head(top).iloc[::-1]
    fig, ax = plt.subplots(figsize=(7.5, 0.42 * len(e) + 1.8))
    for i, (auc, lo, hi) in enumerate(zip(e['auc'], e['ci_low'], e['ci_high'])):
        col = 'tab:blue' if auc > 0.5 else 'tab:orange'
        ax.plot([lo, hi], [i, i], color=col, lw=2)
        ax.plot(auc, i, 'o', color=col)
    ax.axvline(0.5, color='grey', ls='--')
    ax.set_yticks(range(len(e)))
    ax.set_yticklabels([pretty(f) for f in e.index])
    ax.set_xlabel('AUC (0.5 = no difference)')
    ax.set_title('blue = higher in COMMERCIAL descriptions, orange = higher in LIVED-IN descriptions', fontsize=10)
    fig.tight_layout()
    if save:
        fig.savefig(save, dpi=150, bbox_inches='tight')
    plt.show()


def plot_top_terms(assoc, k=15, pos_name='commercial', neg_name='lived-in', save=None):
    """Bar chart of the strongest terms of each side; the label shows the share of hosts using the term
    (first number: pos_name hosts, second number: neg_name hosts)."""
    import matplotlib.pyplot as plt
    top_pos = _top_non_overlapping(assoc, 'z', False, k)
    top_neg = _top_non_overlapping(assoc, 'z', True, k)

    def labels(d):
        return [f'{t}  ({100 * a:.0f}% vs {100 * b:.0f}%)' for t, a, b in zip(d['term'], d['share_pos'], d['share_neg'])]

    fig, axes = plt.subplots(1, 2, figsize=(13, 0.34 * k + 1.8))
    axes[0].barh(labels(top_pos)[::-1], top_pos['z'].values[::-1], color='tab:blue')
    axes[0].set_title(f'More typical of {pos_name.upper()} descriptions')
    axes[1].barh(labels(top_neg)[::-1], -top_neg['z'].values[::-1], color='tab:orange')
    axes[1].set_title(f'More typical of {neg_name.upper()} descriptions')
    for ax in axes:
        ax.set_xlabel('strength of association (z-score)')
    fig.suptitle(f'In brackets: share of {pos_name} hosts vs share of {neg_name} hosts that use the term', y=1.02)
    fig.tight_layout()
    if save:
        fig.savefig(save, dpi=150, bbox_inches='tight')
    plt.show()


def plot_model_auc(raw, save=None):
    """ROC-AUC (mean +- sd over the CV repeats) of every model for commercial vs lived-in."""
    import matplotlib.pyplot as plt
    b = raw.groupby('model', sort=False)['roc_auc'].agg(['mean', 'std']).reset_index()
    fig, ax = plt.subplots(figsize=(7.5, 3.6))
    ax.barh(b['model'], b['mean'], xerr=b['std'].fillna(0), color='tab:blue')
    ax.axvline(0.5, color='grey', ls='--')
    ax.set_xlabel('ROC-AUC, commercial vs lived-in (host-grouped CV)')
    ax.invert_yaxis()
    fig.tight_layout()
    if save:
        fig.savefig(save, dpi=150, bbox_inches='tight')
    plt.show()


# ============================================================================ embeddings
def embed_texts(texts, model_name='sentence-transformers/all-mpnet-base-v2', chunk_words=150, batch_size=32):
    """Document embeddings: one L2-normalised vector per text. The vector length (768 for the default model)
    is fixed by the model, it is not a setting. The model reads at most ~384 word pieces, so each description
    is cut into chunks of `chunk_words` words, every chunk is embedded and the chunk vectors are averaged.
    The default model is English-only; for mixed Danish/English texts use
    'sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2' (384 values, chunk_words=80).
    Needs: pip install sentence-transformers."""
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        raise ImportError('Please install sentence-transformers:  pip install sentence-transformers')
    model = SentenceTransformer(model_name)
    chunks, owner = [], []
    for i, t in enumerate(texts):
        words = t.split()
        for s in range(0, max(len(words), 1), chunk_words):
            chunks.append(' '.join(words[s:s + chunk_words]))
            owner.append(i)
    E = model.encode(chunks, batch_size=batch_size, show_progress_bar=True, normalize_embeddings=True)
    owner = np.array(owner)
    out = np.zeros((len(texts), E.shape[1]), dtype=np.float32)
    for i in range(len(texts)):
        out[i] = E[owner == i].mean(axis=0)
    return out / np.linalg.norm(out, axis=1, keepdims=True).clip(min=1e-9)
