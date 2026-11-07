#!/usr/bin/env python3
"""
Scrape the FULL listing description ("About this space") for the final sample.

The description column of Inside Airbnb is cut off. On the listing page the text is also
shortened until you click "Show more", which opens an "About this space" window. This script
opens each listing of final_sample_ids.csv in a real (headless) Chromium via Playwright, opens that
window and saves its text. If Airbnb shows an automatic translation ("Translation on"), it clicks
"Show original", so you get the text in the language the host wrote it in.

Results go to  <DATA_DIR>/descriptions_full.jsonl  (one JSON object per line, no line-break problems).
Read it in pandas with:   pd.read_json(path, lines=True, dtype=False)
Resumable: finished listings (status "ok") are skipped when you run it again.

Needs:  pip install playwright tqdm  &&  playwright install chromium
Run it in a TERMINAL (Playwright does not work inside Jupyter):
    python scrape_descriptions.py --debug-id 527702 --headed   # 1) look at ONE listing first
    python scrape_descriptions.py --limit 5 --headed           # 2) small test
    python scrape_descriptions.py                              # 3) all 450 (roughly 1-1.5 hours)

Like the photo download, this reads public listing pages, which is a grey area in Airbnb's terms
of service: keep the delays, do not parallelise, use the data for the course project only. The
texts can contain names or phone numbers: do not commit the output file to GitHub.
"""
import argparse
import datetime as dt
import json
import random
import re
import time

import pandas as pd

try:
    from tqdm.auto import tqdm
except ImportError:
    raise SystemExit("Please install tqdm first:  pip install tqdm")

import config
from download_photos import BrowserFetcher

OUT_JSONL = config.DATA_DIR / "descriptions_full.jsonl"

MORE = re.compile(r"show more", re.I)
# lines of the dialog that belong to the interface, not to the description
UI_LINE = re.compile(r"^(about this space|translation on|show original|show translation|translate|"
                     r"translated from .*|close|show less)$", re.I)


# --------------------------- reading the page --------------------------------
def clean_dialog_text(raw):
    lines = [ln.strip() for ln in (raw or "").replace("\r", "").split("\n")]
    text = "\n".join(ln for ln in lines if not UI_LINE.match(ln))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def about_dialog(page):
    """The open dialog that contains 'About this space' -> (locator, text) or (None, '')."""
    for d in page.locator('[role="dialog"]').all():
        try:
            t = d.inner_text(timeout=2000)
        except Exception:
            continue
        if re.search(r"about this space", t, re.I):
            return d, t
    return None, ""


def read_about(page):
    """If the 'About this space' window is open: its text (original language). Else (None, False)."""
    d, t = about_dialog(page)
    if d is None:
        return None, False
    translated = False
    try:
        btn = d.get_by_role("button", name=re.compile(r"show original", re.I))
        if btn.count():                          # Airbnb shows a machine translation: switch it off
            translated = True
            btn.first.click(timeout=3000)
            page.wait_for_timeout(1500)
            d2, t2 = about_dialog(page)
            if d2 is not None:
                t = t2
    except Exception:
        pass
    return clean_dialog_text(t), translated


def click_show_more(page):
    """Click 'Show more' buttons (description section first) until the About window opens."""
    candidates = []
    sec = page.locator('[data-section-id^="DESCRIPTION"]')
    if sec.count():
        candidates.append(sec.first.locator("button").filter(has_text=MORE))
    candidates.append(page.get_by_role("button", name=MORE))
    for loc in candidates:
        try:
            n = min(loc.count(), 8)
        except Exception:
            continue
        for i in range(n):
            try:
                btn = loc.nth(i)
                btn.scroll_into_view_if_needed(timeout=3000)
                btn.click(timeout=3000)
                page.wait_for_timeout(1500)
            except Exception:
                continue
            text, translated = read_about(page)
            if text:
                return text, translated
            page.keyboard.press("Escape")
            page.wait_for_timeout(500)
    return None, False


def read_inline(page):
    """Short descriptions have no 'Show more': read the description section on the page itself.
    Returns (text, maybe_truncated)."""
    sec = page.locator('[data-section-id^="DESCRIPTION"]')
    if not sec.count():
        return None, False
    try:
        text = clean_dialog_text(sec.first.inner_text(timeout=3000))
        has_more = sec.first.locator("button").filter(has_text=MORE).count() > 0
        return text, has_more
    except Exception:
        return None, False


def fetch_description(fetcher, lid):
    page = fetcher.page
    rec = {"text": "", "translated": False, "source": "", "note": "", "http": None}
    try:
        resp = page.goto(f"https://www.airbnb.com/rooms/{lid}?modal=DESCRIPTION",
                         wait_until="domcontentloaded", timeout=45000)
        rec["http"] = resp.status if resp else None
        if rec["http"] != 200:
            rec["note"] = f"page_http_{rec['http']}"
            return rec
        page.wait_for_timeout(3000)
        fetcher._accept_cookies()

        text, translated = read_about(page)      # 1) the window may already be open (modal=DESCRIPTION)
        source = "modal_url"
        if not text:
            text, translated = click_show_more(page)   # 2) click "Show more"
            source = "click"
        if not text:
            text, maybe_truncated = read_inline(page)  # 3) short description shown directly on the page
            source = "inline"
            if text and maybe_truncated:
                rec["note"] = "inline_maybe_truncated"
        rec.update(text=text or "", translated=translated, source=source if text else "")
    except Exception as e:                       # timeouts, navigation errors, ...
        rec["note"] = f"browser_error_{type(e).__name__}"
    return rec


# --------------------------- results file ------------------------------------
def read_results():
    """{id: last record}. Later lines win, so a retried listing replaces its earlier failure."""
    recs = {}
    if OUT_JSONL.exists():
        with open(OUT_JSONL, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:     # half-written last line after a crash
                    continue
                recs[r["id"]] = r
    return recs


# --------------------------- diagnosing one listing --------------------------
def debug(lid, headed):
    """Everything about ONE listing in DATA_DIR/debug/<id>/: screenshot, html, text, buttons, sections."""
    out = config.DATA_DIR / "debug" / lid
    out.mkdir(parents=True, exist_ok=True)
    fetcher = BrowserFetcher(headed)
    try:
        rec = fetch_description(fetcher, lid)
        page = fetcher.page
        page.screenshot(path=str(out / "description.png"))
        (out / "description_page.html").write_text(page.content(), encoding="utf-8")
        (out / "description_text.txt").write_text(rec["text"], encoding="utf-8")
        sections = page.eval_on_selector_all(
            "[data-section-id]", "els => els.map(e => e.getAttribute('data-section-id'))")
        buttons = page.eval_on_selector_all(
            "button", "els => els.map(e => (e.innerText || '').trim()).filter(t => /show|more|original|translat/i.test(t))")
        print(f"HTTP {rec['http']} | source: {rec['source'] or '-'} | note: {rec['note'] or '-'} | "
              f"translation was on: {rec['translated']} | {len(rec['text'])} characters")
        print("\nFirst 400 characters:\n", rec["text"][:400])
        print("\nLast 200 characters:\n", rec["text"][-200:])
        print("\nsection ids on the page:", sections)
        print("buttons mentioning show/more/original/translate:", buttons)
        print(f"\nFiles for this listing are in: {out}")
    finally:
        fetcher.close()


# --------------------------- main --------------------------------------------
def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--limit", type=int, default=None, help="only the first N listings (testing)")
    p.add_argument("--ids", nargs="+", default=None, help="only these listing ids")
    p.add_argument("--headed", action="store_true", help="show the browser window")
    p.add_argument("--debug-id", default=None, help="diagnose a single listing id and exit")
    args, _ = p.parse_known_args()
    return args


def main():
    a = parse_args()
    if a.debug_id:
        debug(a.debug_id, a.headed)
        return

    ids = pd.read_csv(config.FINAL_IDS_CSV, dtype=str, usecols=["id"])["id"].tolist()   # file order
    if a.ids:
        ids = [i for i in ids if i in set(a.ids)]
    if a.limit:
        ids = ids[:a.limit]

    try:    # length of the cut description in the Inside Airbnb file, for comparison
        csv_len = (pd.read_csv(config.LISTINGS_CSV, usecols=["id", "description"], dtype={"id": str},
                               encoding="utf-8-sig").set_index("id")["description"]
                   .fillna("").str.len().to_dict())
    except Exception:
        csv_len = {}

    results = read_results()
    todo = [i for i in ids if results.get(i, {}).get("status") != "ok"]
    print(f"{len(ids)} listings, {len(ids) - len(todo)} already done (skipped), {len(todo)} to do")

    fetcher = BrowserFetcher(a.headed)
    blocked = 0
    pbar = tqdm(total=len(ids), initial=len(ids) - len(todo), desc="Descriptions", unit="listing")
    try:
        for lid in todo:
            rec = fetch_description(fetcher, lid)
            if rec["http"] in (403, 429):
                blocked += 1
            elif rec["http"] is not None:
                blocked = 0

            if rec["text"] and rec["note"] != "inline_maybe_truncated":
                status = "ok"
            elif rec["text"]:
                status = "truncated"             # saved, but retried the next time
            elif rec["note"]:
                status = "error"
            else:
                status = "no_description"
            out = {"id": lid, "status": status, "description_full": rec["text"],
                   "n_chars_full": len(rec["text"]), "n_chars_csv": int(csv_len.get(lid, 0)),
                   "translation_was_on": rec["translated"], "source": rec["source"], "note": rec["note"],
                   "scraped_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
            with open(OUT_JSONL, "a", encoding="utf-8") as f:
                f.write(json.dumps(out, ensure_ascii=False) + "\n")
            results[lid] = out

            pbar.update(1)
            pbar.set_postfix(ok=sum(r["status"] == "ok" for r in results.values() if r["id"] in set(ids)),
                             last=status)
            if status in ("error", "no_description"):
                tqdm.write(f"  {status}: {lid} {rec['note']}")
            if blocked >= config.MAX_CONSECUTIVE_BLOCKS:
                tqdm.write(f"\nAirbnb answered 403/429 {blocked} times in a row: you are probably being "
                           "blocked. Stopping. Wait an hour or so and run the same command again.")
                break
            time.sleep(random.uniform(config.MIN_DELAY, config.MAX_DELAY))
    except KeyboardInterrupt:
        tqdm.write("\nInterrupted. Progress is saved; run the same command again to continue.")
    finally:
        pbar.close()
        fetcher.close()

    # --- summary ---
    mine = pd.DataFrame([results[i] for i in ids if i in results])
    print("\nStatus:\n", mine["status"].value_counts().to_string())
    ok = mine[mine["status"] == "ok"]
    if len(ok):
        print(f"\nFull description (characters): median {ok['n_chars_full'].median():.0f}, "
              f"mean {ok['n_chars_full'].mean():.0f}, max {ok['n_chars_full'].max()}")
        both = ok[ok["n_chars_csv"] > 0]
        if len(both):
            ratio = both["n_chars_full"] / both["n_chars_csv"]
            print(f"Full text vs. cut text in the Inside Airbnb file: median ratio {ratio.median():.2f}; "
                  f"{(ratio > 1.1).mean():.0%} of listings are more than 10% longer when scraped")
        print(f"Translation was switched on for {int(ok['translation_was_on'].sum())} listings "
              "(original text was requested for those)")


if __name__ == "__main__":
    main()
