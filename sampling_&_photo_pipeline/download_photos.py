#!/usr/bin/env python3
"""
STEP 2 - Download listing photos: one folder per listing (folder name = listing id),
photos named 01.jpg, 02.jpg, ... Listings are processed in the order of the input CSV.

Modes (config.PHOTO_MODE or --mode)
  cover   : only picture_url from the Inside Airbnb file (1 photo per listing). Robust.
  all     : downloads the static HTML of the listing page and extracts photo URLs.
            Often incomplete: the page only contains the first few photos.
  browser : opens the listing in a real (headless) Chromium via Playwright, opens the photo
            gallery, scrolls it and collects every photo, like a person would. Slowest but
            by far the most complete. Needs:  pip install playwright && playwright install chromium
            Does NOT work inside Jupyter (use the terminal).
  If a page yields nothing, the cover photo is used as a fallback (status "cover_only").

There is no official Airbnb API for photos; modes "all" and "browser" read the public listing
page, which is a grey area in Airbnb's terms of service. Keep the delays, do not parallelise.

Progress / crashes: a progress bar shows speed, ETA and ok/failed counts. Every photo is saved
the moment it is downloaded and every finished listing is appended to download_log.csv, so after
a crash or Ctrl-C just run the same command again: finished listings are skipped.

Usage
  python download_photos.py --limit 5                    # test run
  python download_photos.py                              # everything in config.SAMPLE_CSV
  python download_photos.py --redo-below 3               # redo listings that have < 3 photos
  python download_photos.py --redo-all                   # redo everything with the current mode
  python download_photos.py --debug-id 32379 --mode browser --headed   # diagnose one listing
"""
import argparse
import html
import random
import re
import shutil
import time
from pathlib import Path

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

try:
    from tqdm.auto import tqdm   # nice bar in Jupyter, text bar in the terminal
except ImportError:
    raise SystemExit("Please install tqdm first:  pip install tqdm")

import config
from common import IMG_EXT, count_photos, migrate_old_log, read_log

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
IMG_RE = re.compile(r"https://a0\.muscache\.com/(?:im/)?(?:pictures|ximg)/[^\s\"'<>\\)]+")
TAG_RE = re.compile(r"Hosting-(\d+)")
BAD_PARTS = ("/user/", "/users/", "/profile", "AirbnbPlatformAssets", "airbnb-platform-assets", "/icons/")
CT_EXT = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}


# --------------------------- extracting photo URLs ---------------------------
def clean_page_text(text):
    return html.unescape(text).replace("\\u002F", "/").replace("\\/", "/")


def photo_urls_from_text(text, listing_id):
    """Distinct photo URLs (page order). Photos tagged with ANOTHER listing's id (e.g. 'similar
    listings') are dropped. Returns (urls, has_own_tag)."""
    seen, urls = set(), []
    for u in IMG_RE.findall(text):
        base = u.split("?")[0]
        if base in seen or not base.lower().endswith(IMG_EXT):
            continue
        seen.add(base)
        if any(b in base for b in BAD_PARTS):
            continue
        tag = TAG_RE.search(base)
        if tag and tag.group(1) != str(listing_id):
            continue
        urls.append(base)
    return urls, any(f"Hosting-{listing_id}" in u for u in urls)


def make_session():
    s = requests.Session()
    retry = Retry(total=4, backoff_factor=1.5, status_forcelist=(429, 500, 502, 503, 504),
                  allowed_methods=("GET",), respect_retry_after_header=True)
    s.mount("https://", HTTPAdapter(max_retries=retry))
    s.headers.update({"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
    return s


def static_photo_urls(session, lid):
    """Mode 'all'. Returns (urls, note, http_status)."""
    try:
        resp = session.get(f"https://www.airbnb.com/rooms/{lid}", timeout=30)
    except requests.RequestException as e:
        return [], f"page_error_{type(e).__name__}", None
    if resp.status_code != 200:
        return [], f"page_http_{resp.status_code}", resp.status_code
    urls, own = photo_urls_from_text(clean_page_text(resp.text), lid)
    return urls, ("" if own or not urls else "untagged_urls"), 200


# JS run inside the page: picks the dialog containing most images (the photo gallery),
# returns all image-ish attribute values in it.
HARVEST_JS = """() => {
  let root = document, best = 0;
  document.querySelectorAll('[role="dialog"]').forEach(d => {
    const n = d.querySelectorAll('img').length; if (n > best) { best = n; root = d; }
  });
  const vals = [];
  root.querySelectorAll('img, source').forEach(el => {
    ['src', 'srcset', 'data-original-uri'].forEach(a => { const v = el.getAttribute(a); if (v) vals.push(v); });
  });
  return {inDialog: best > 0, vals: vals};
}"""
SCROLL_JS = """() => {
  let root = document.body, best = 0;
  document.querySelectorAll('[role="dialog"]').forEach(d => {
    const n = d.querySelectorAll('img').length; if (n > best) { best = n; root = d; }
  });
  root.querySelectorAll('*').forEach(el => {
    const oy = getComputedStyle(el).overflowY;
    if ((oy === 'auto' || oy === 'scroll') && el.scrollHeight > el.clientHeight + 50) el.scrollTop += 2500;
  });
}"""


class BrowserFetcher:
    """Mode 'browser': a real Chromium (Playwright) that opens the photo gallery of a listing."""

    def __init__(self, headed=False):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise SystemExit("Browser mode needs Playwright:\n  pip install playwright\n"
                             "  playwright install chromium\n(or use --mode all / --mode cover)")
        self._pw = sync_playwright().start()
        self.browser = self._pw.chromium.launch(headless=not headed)
        self.ctx = self.browser.new_context(locale="en-US", user_agent=UA,
                                            viewport={"width": 1280, "height": 900})
        self.page = self.ctx.new_page()

    def close(self):
        for obj in (self.ctx, self.browser):
            try:
                obj.close()
            except Exception:
                pass
        try:
            self._pw.stop()
        except Exception:
            pass

    def _accept_cookies(self):
        try:
            btn = self.page.get_by_role("button", name=re.compile(r"^(accept( all)?|ok|got it)$", re.I))
            if btn.count():
                btn.first.click(timeout=2000)
        except Exception:
            pass

    def _open_gallery(self):
        page = self.page
        attempts = (
            lambda: page.get_by_role("button", name=re.compile(r"show all (\d+ )?photos", re.I)).first.click(timeout=4000),
            lambda: page.locator("img[data-original-uri]").first.click(timeout=4000),
        )
        for attempt in attempts:
            try:
                attempt()
                page.wait_for_timeout(1500)
                if page.locator('[role="dialog"]').count():
                    return
            except Exception:
                continue

    def _harvest(self, lid):
        data = self.page.evaluate(HARVEST_JS)
        urls, _ = photo_urls_from_text(clean_page_text("\n".join(data["vals"])), lid)
        return urls, data["inDialog"]

    def photo_urls(self, lid):
        """Returns (urls, note, http_status)."""
        page = self.page
        try:
            resp = page.goto(f"https://www.airbnb.com/rooms/{lid}?modal=PHOTO_TOUR_SCROLLABLE",
                             wait_until="domcontentloaded", timeout=45000)
            status = resp.status if resp else None
            if status != 200:
                return [], f"page_http_{status}", status
            page.wait_for_timeout(3000)
            self._accept_cookies()
            if not page.locator('[role="dialog"]').count():
                self._open_gallery()
            page.mouse.move(640, 450)
            ordered, seen, stale, in_dialog = [], set(), 0, False
            for _ in range(60):
                urls, in_dialog = self._harvest(lid)
                new = [u for u in urls if u not in seen]
                seen.update(new)
                ordered.extend(new)
                stale = 0 if new else stale + 1
                if stale >= 4:
                    break
                page.mouse.wheel(0, 3000)
                page.evaluate(SCROLL_JS)
                page.wait_for_timeout(500)
            return ordered, ("" if in_dialog else "no_gallery_dialog"), status
        except Exception as e:  # timeouts, navigation errors, ...
            return [], f"browser_error_{type(e).__name__}", None


# --------------------------- downloading ------------------------------------
def download_image(session, url, stem, resize):
    """Download one image to <stem>.<ext>. Returns True on success."""
    fetch = f"{url}?im_w={config.IMG_WIDTH}" if resize and "?" not in url else url
    try:
        r = session.get(fetch, timeout=30)
    except requests.RequestException:
        return False
    ctype = r.headers.get("Content-Type", "").split(";")[0].strip().lower()
    if r.status_code != 200 or not ctype.startswith("image/") or len(r.content) < 1000:
        return False
    dest = stem.with_suffix(CT_EXT.get(ctype, ".jpg"))
    tmp = dest.with_suffix(dest.suffix + ".part")
    tmp.write_bytes(r.content)
    tmp.replace(dest)
    return True


def download_all(session, urls, folder):
    """Download a list of photo URLs into `folder` as 01.jpg, 02.jpg, ... Returns the number saved."""
    folder.mkdir(parents=True, exist_ok=True)
    ok = 0
    for i, u in enumerate(tqdm(urls, desc=f"  {folder.name}", leave=False, unit="img"), 1):
        ok += download_image(session, u, folder / f"{i:02d}", True)
        time.sleep(0.2)
    return ok


def _restore(folder, old_dir):
    """Undo a redo: remove new photos, move the old ones back."""
    for f in list(folder.iterdir()):
        if f.is_file() and (f.suffix.lower() in IMG_EXT or f.suffix == ".part"):
            f.unlink()
    for f in list(old_dir.iterdir()):
        f.rename(folder / f.name)
    old_dir.rmdir()


def run_download(records, out_dir=None, mode=None, redo_below=None, headed=False):
    """Download photos for `records` (list of dicts with 'id' and, for cover mode, 'picture_url').
    Resumable. Appends one line per finished listing to config.DOWNLOAD_LOG."""
    out_dir = Path(out_dir or config.PHOTOS_DIR)
    mode = mode or config.PHOTO_MODE
    out_dir.mkdir(parents=True, exist_ok=True)
    migrate_old_log()
    log_path = Path(config.DOWNLOAD_LOG)
    if not log_path.exists():
        log_path.write_text("id,status,n_images,source,note\n", encoding="utf-8")
    log = read_log(log_path)

    for rec in records:                      # undo any redo that was interrupted by a crash
        old_dir = out_dir / rec["id"] / "_old"
        if old_dir.exists():
            _restore(out_dir / rec["id"], old_dir)

    def finished(lid):
        status, _ = log.get(lid, ("", 0))
        if status not in ("ok", "cover_only"):
            return False
        return not (redo_below is not None and count_photos(out_dir / lid) < redo_below)

    n_done_before = sum(finished(r["id"]) for r in records)
    print(f"{len(records)} listings, mode={mode}, {n_done_before} already done (skipped)")

    session = make_session()
    fetcher = BrowserFetcher(headed) if mode == "browser" else None
    counts = {"ok": 0, "cover_only": 0, "failed": 0}
    n_photos, blocked = 0, 0
    pbar = tqdm(total=len(records), initial=n_done_before, desc="Listings", unit="listing")
    try:
        for rec in records:
            lid = rec["id"]
            if finished(lid):
                continue
            folder = out_dir / lid
            folder.mkdir(exist_ok=True)
            old_dir = folder / "_old"
            if old_dir.exists():                                       # crashed in the middle of a redo
                _restore(folder, old_dir)
            prev_status, prev_n = log.get(lid, ("", 0))
            redo = prev_status in ("ok", "cover_only") and count_photos(folder) > 0   # redone on purpose
            for f in folder.iterdir():
                if f.is_file() and f.suffix == ".part":                # leftovers of an interrupted download
                    f.unlink()
            if redo:                                                   # keep old photos until the new ones worked
                old_dir.mkdir()
                for f in list(folder.iterdir()):
                    if f.is_file() and f.suffix.lower() in IMG_EXT:
                        f.rename(old_dir / f.name)

            urls, source, note, resize, http_status = [], "", "", True, None
            if mode == "all":
                urls, note, http_status = static_photo_urls(session, lid)
                source = "page"
            elif mode == "browser":
                urls, note, http_status = fetcher.photo_urls(lid)
                source = "browser"
            if http_status in (403, 429):
                blocked += 1
            elif http_status is not None:
                blocked = 0
            if not urls and isinstance(rec.get("picture_url"), str) and rec["picture_url"]:
                urls, source, resize = [rec["picture_url"]], "cover", False

            ok = 0
            for i, u in enumerate(tqdm(urls, desc=f"  photos {lid}", leave=False, unit="img"), 1):
                stem = folder / f"{i:02d}"
                if any(p for p in folder.glob(f"{i:02d}.*") if p.suffix != ".part") \
                        or download_image(session, u, stem, resize):
                    ok += 1
                time.sleep(0.2)

            if ok == 0:
                status = "failed"
            elif mode != "cover" and source == "cover":
                status = "cover_only"
            else:
                status = "ok"
            if redo:
                if status == "ok":
                    shutil.rmtree(old_dir)
                else:                          # the redo was not successful: keep what we had
                    _restore(folder, old_dir)
                    status, ok, source = prev_status, prev_n, "kept_old"
                    note = f"{note} redo_failed_kept_old".strip()
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(f"{lid},{status},{ok},{source},{note}\n")
            log[lid] = (status, ok)

            counts[status] += 1
            n_photos += ok
            pbar.update(1)
            pbar.set_postfix(ok=counts["ok"], cover_only=counts["cover_only"],
                             failed=counts["failed"], photos=n_photos)
            if status == "failed":
                tqdm.write(f"  failed: {lid} {note}")

            if blocked >= config.MAX_CONSECUTIVE_BLOCKS:
                tqdm.write(f"\nAirbnb answered 403/429 {blocked} times in a row: you are probably being "
                           "blocked. Stopping. Wait an hour or so and re-run (progress is kept), "
                           "or use --mode cover.")
                break
            if mode != "cover":
                time.sleep(random.uniform(config.MIN_DELAY, config.MAX_DELAY))
    except KeyboardInterrupt:
        tqdm.write("\nInterrupted. Progress is saved; run the same command again to continue.")
    finally:
        pbar.close()
        if fetcher:
            fetcher.close()
    return counts


# --------------------------- diagnosing one listing --------------------------
def debug_listing(lid, mode, headed):
    """Compare what the static page and (in browser mode) the real browser find for ONE listing.
    Everything is saved in ONE folder: <DATA_DIR>/debug/<id>/ with page.html, screenshot.png,
    static/ (photos found in the page source) and browser/ (photos found in the gallery)."""
    out = config.DATA_DIR / "debug" / lid
    out.mkdir(parents=True, exist_ok=True)
    session = make_session()
    resp = session.get(f"https://www.airbnb.com/rooms/{lid}", timeout=30)
    (out / "page.html").write_text(resp.text, encoding="utf-8")
    text = clean_page_text(resp.text)
    raw = IMG_RE.findall(text)
    bases = {u.split("?")[0] for u in raw}
    static_urls, own = photo_urls_from_text(text, lid)
    print(f"[static page] HTTP {resp.status_code}, html {len(resp.text):,} chars")
    print(f"  muscache URLs: {len(raw)} total, {len(bases)} distinct; "
          f"tagged Hosting-{lid}: {sum(f'Hosting-{lid}' in b for b in bases)}")
    n = download_all(session, static_urls, out / "static")
    print(f"  usable photo URLs: {len(static_urls)}, downloaded {n} -> {out / 'static'}")
    if mode == "browser":
        fetcher = BrowserFetcher(headed)
        try:
            urls_b, note, status = fetcher.photo_urls(lid)
            fetcher.page.screenshot(path=str(out / "screenshot.png"))
        finally:
            fetcher.close()
        n = download_all(session, urls_b, out / "browser")
        print(f"[browser] HTTP {status}, photos found: {len(urls_b)}, downloaded {n}, note: {note or '-'}"
              f" -> {out / 'browser'}")
        only_s = [u for u in static_urls if u not in set(urls_b)]
        only_b = [u for u in urls_b if u not in set(static_urls)]
        print(f"  only in static page: {len(only_s)}   only in browser gallery: {len(only_b)}")
        for u in only_s:
            print("    static-only :", u.rsplit('/', 1)[-1])
        for u in only_b:
            print("    browser-only:", u.rsplit('/', 1)[-1])
    print(f"\nAll debug files for this listing are in: {out}")


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sample", default=str(config.SAMPLE_CSV))
    p.add_argument("--out-dir", default=str(config.PHOTOS_DIR))
    p.add_argument("--mode", choices=["cover", "all", "browser"], default=config.PHOTO_MODE)
    p.add_argument("--limit", type=int, default=None, help="only the first N listings (testing)")
    p.add_argument("--ids", nargs="+", default=None, help="only these listing ids")
    p.add_argument("--redo-below", type=int, default=None, metavar="N",
                   help="re-download listings that currently have fewer than N photos")
    p.add_argument("--redo-all", action="store_true",
                   help="re-download every listing with the current mode (old photos are kept if the redo fails)")
    p.add_argument("--headed", action="store_true", help="browser mode: show the browser window")
    p.add_argument("--debug-id", default=None, help="diagnose a single listing id and exit")
    args, _ = p.parse_known_args()   # ignores Jupyter's own arguments
    return args


def main():
    a = parse_args()
    if a.debug_id:
        debug_listing(a.debug_id, a.mode, a.headed)
        return
    df = pd.read_csv(a.sample, dtype=str, encoding="utf-8-sig", keep_default_na=False)  # keeps CSV order
    if a.ids:
        df = df[df["id"].isin(a.ids)]
    if a.limit:
        df = df.head(a.limit)
    if a.mode == "cover" and "picture_url" not in df.columns:
        raise SystemExit("The sample has no picture_url column; re-run sample_listings.py.")
    redo_below = 10**9 if a.redo_all else a.redo_below
    run_download(df.to_dict("records"), a.out_dir, a.mode, redo_below, a.headed)
    log = read_log(config.DOWNLOAD_LOG)
    ids = list(df["id"])
    stat = pd.Series([log[i][0] if i in log else "not_attempted" for i in ids]).value_counts()
    print("\nStatus of these listings (from the log):\n", stat.to_string())
    n_ph = pd.Series([count_photos(Path(a.out_dir) / i) for i in ids])
    bins = [(0, 0, "0"), (1, 1, "1"), (2, 2, "2"), (3, 4, "3-4"), (5, 9, "5-9"), (10, 19, "10-19"), (20, 10**9, "20+")]
    print("Photos per listing ->", ", ".join(f"{lab}: {int(((n_ph >= lo) & (n_ph <= hi)).sum())}" for lo, hi, lab in bins))


if __name__ == "__main__":
    main()
