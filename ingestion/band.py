"""Collect the official USD/MAD fluctuation band published by Bank Al-Maghrib.

The band page shows only today's lower and upper limits. To get a history,
archived copies of the page are read from the Internet Archive (Wayback
Machine). Each observation is stored in data/raw/band/<date>.json.

These limits are used later to calibrate the central-rate formula
(the two fixed basket reference rates are not published).

The pair of limits is recognised by its ratio: with a +/-5% band,
upper / lower = 1.05 / 0.95 = 1.1053 (and 1.0513 for the older +/-2.5% band).
"""

import argparse
import json
import re
import time
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

from ingestion.ingest import write_atomic

PAGE_URLS = [
    "https://www.bkam.ma/Marches/Principaux-indicateurs/Marche-des-changes/Cours-de-change/Bande-de-fluctuation",
    "https://www.bkam.ma/fr/Marches/Principaux-indicateurs/Marche-des-changes/Cours-de-change/Bande-de-fluctuation",
]
BAND_RATIOS = {5.0: 1.05 / 0.95, 2.5: 1.025 / 0.975}
NUMBER = re.compile(r"(?<![\d,.])(\d{1,2}[,.]\d{4})(?![\d])")
HEADERS = {"User-Agent": "Mozilla/5.0 (bam-dirham-pipeline; research)"}


def fetch(url: str, timeout=60) -> str:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def parse_band(html: str):
    """Return (lower, upper, half_width_pct) or None."""
    text = re.sub(r"<[^>]+>", " ", html)
    values = [float(v.replace(",", ".")) for v in NUMBER.findall(text)]
    values = [v for v in values if 6 < v < 14]  # plausible USD/MAD levels
    for i, lo in enumerate(values):
        for hi in values[i + 1:i + 6]:
            for half_width, ratio in BAND_RATIOS.items():
                if hi > lo and abs(hi / lo - ratio) < 0.0006:
                    return lo, hi, half_width
    return None


def save(out: Path, day: str, lo: float, hi: float, half_width: float, source: str):
    write_atomic(out / f"{day}.json", {
        "date": day, "lower": lo, "upper": hi,
        "central": round((lo + hi) / 2, 6), "half_width_pct": half_width,
        "source": source,
    })


def collect_today(out: Path, stats: dict):
    for url in PAGE_URLS:
        try:
            band = parse_band(fetch(url))
        except Exception as e:
            stats["today_error"] = type(e).__name__
            continue
        if band:
            save(out, date.today().isoformat(), *band, source="bkam.ma")
            stats["today"] = "saved"
            return
    stats.setdefault("today", "not found")


def collect_archive(out: Path, stats: dict, max_snapshots: int, deadline: float):
    snapshots = {}
    for url in PAGE_URLS:
        q = urllib.parse.urlencode({
            "url": url.split("://", 1)[1], "output": "json",
            "filter": "statuscode:200", "collapse": "timestamp:8",
        })
        try:
            rows = json.loads(fetch(f"https://web.archive.org/cdx/search/cdx?{q}") or "[]")
        except Exception as e:
            stats["cdx_error"] = type(e).__name__
            continue
        for row in rows[1:]:  # first row is the header
            ts, original = row[1], row[2]
            snapshots.setdefault(ts[:8], (ts, original))
    stats["archive_snapshots_listed"] = len(snapshots)
    done = parsed = failed = 0
    for day8, (ts, original) in sorted(snapshots.items()):
        day = f"{day8[:4]}-{day8[4:6]}-{day8[6:]}"
        if (out / f"{day}.json").exists():
            continue
        if done >= max_snapshots or time.time() > deadline:
            stats["archive_stopped"] = "limit reached, will resume next run"
            break
        done += 1
        try:
            html = fetch(f"https://web.archive.org/web/{ts}id_/{original}")
            band = parse_band(html)
        except Exception:
            band = None
        if band:
            save(out, day, *band, source=f"web.archive.org/{ts}")
            parsed += 1
        else:
            failed += 1
            write_atomic(out / "_unparsed" / f"{day}.json", {"timestamp": ts})
        time.sleep(2)  # be gentle with the Internet Archive
    stats.update(archive_tried=done, archive_parsed=parsed, archive_unparsed=failed)


def main(argv=None):
    p = argparse.ArgumentParser(description="Collect the USD/MAD fluctuation band.")
    p.add_argument("--data-dir", default="data/raw", type=Path)
    p.add_argument("--max-snapshots", type=int, default=400)
    p.add_argument("--budget-minutes", type=float, default=60)
    p.add_argument("--stats-file", type=Path, default=None)
    args = p.parse_args(argv)
    out = args.data_dir / "band"
    stats: dict = {}
    collect_today(out, stats)
    collect_archive(out, stats, args.max_snapshots, time.time() + args.budget_minutes * 60)
    stats["observations"] = len(list(out.glob("*.json")))
    years = {}
    for f in out.glob("*.json"):
        years[f.stem[:4]] = years.get(f.stem[:4], 0) + 1
    stats["observations_per_year"] = dict(sorted(years.items()))
    print(stats)
    if args.stats_file:
        write_atomic(args.stats_file, stats)


if __name__ == "__main__":
    main()
