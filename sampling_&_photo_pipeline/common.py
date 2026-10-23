"""Small helpers shared by the pipeline scripts."""
import datetime as dt
import hashlib
import json
import platform
import shutil
from pathlib import Path

import pandas as pd

import config

IMG_EXT = (".jpg", ".jpeg", ".png", ".webp")


def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def sha256_ids(ids):
    return hashlib.sha256("\n".join(sorted(map(str, ids))).encode()).hexdigest()


def update_manifest(section, info):
    """Record parameters / versions / hashes of a pipeline step in run_manifest.json."""
    path = Path(config.MANIFEST_JSON)
    manifest = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    manifest[section] = {
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "python": platform.python_version(),
        "pandas": pd.__version__,
        **info,
    }
    path.write_text(json.dumps(manifest, indent=2, default=str), encoding="utf-8")


def tidy(frame):
    """Drop free-text columns and remove line breaks: 1 listing = exactly 1 line in the CSV."""
    frame = frame.drop(columns=[c for c in config.DROP_TEXT_COLS if c in frame.columns]).copy()
    for c in frame.columns:
        if pd.api.types.is_object_dtype(frame[c]) or pd.api.types.is_string_dtype(frame[c]):
            frame[c] = frame[c].astype(str).str.replace(r"[\r\n]+", " ", regex=True).replace("nan", "")
    return frame


def count_photos(folder):
    folder = Path(folder)
    if not folder.is_dir():
        return 0
    return sum(1 for f in folder.iterdir() if f.suffix.lower() in IMG_EXT)


def read_log(path):
    """download_log.csv -> {id: (status, n_images)}; the LAST entry per id wins."""
    path = Path(path)
    if not path.exists():
        return {}
    d = pd.read_csv(path, dtype=str).fillna("").drop_duplicates("id", keep="last")
    return {r.id: (r.status, int(float(r.n_images or 0))) for r in d.itertuples()}


def migrate_old_log():
    """Older versions kept the log inside the photo folder; move it next to the data."""
    old = Path(config.PHOTOS_DIR) / "download_log.csv"
    if old.exists() and not Path(config.DOWNLOAD_LOG).exists():
        shutil.move(str(old), str(config.DOWNLOAD_LOG))
        print(f"Moved download log to {config.DOWNLOAD_LOG}")


def photo_folder(lid):
    """Where the photos of a listing currently are: photo folder first, then the excluded folder."""
    for base in (config.PHOTOS_DIR, config.EXCLUDED_DIR):
        if count_photos(Path(base) / lid) > 0:
            return Path(base) / lid
    return Path(config.PHOTOS_DIR) / lid
