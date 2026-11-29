"""Download Bank Al-Maghrib data into data/raw, one file per call.

Sources
- fx:     reference exchange rates (CoursVirement), one call per weekday
- curve:  Treasury bond yield curve (CourbeBDT), one call per weekday
- policy: monetary policy operations (GenTELADJ), one call per year

Design rules
- a file that exists is never downloaded again (resumable backfill);
- files are written to a temp name then renamed, so no half-written file;
- an empty answer for a recent day is not stored, because the data may
  arrive later; an empty answer for an older day is stored as [] so the
  day is not asked again (weekends already skipped, this covers holidays);
- each source runs in its own thread, because each key has its own limit;
- a time budget stops the run cleanly so the next run can resume.
"""

import argparse
import json
import os
import threading
import time
from datetime import date, timedelta
from pathlib import Path

from ingestion.bam_client import ApiError, BamClient, QuotaExceeded

RECENT_DAYS = 10  # empty answers newer than this are retried later


def write_atomic(path: Path, rows) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def weekdays(start: date, end: date):
    d = start
    while d <= end:
        if d.weekday() < 5:
            yield d
        d += timedelta(days=1)


SOURCES = {
    "fx": {
        "key": "BAM_KEY_COURS",
        "path": "/cours/Version1/api/CoursVirement",
        "params": lambda d: {"date": f"{d.isoformat()}T17:00:00"},
    },
    "curve": {
        "key": "BAM_KEY_TAUX",
        "path": "/mo/Version1/api/CourbeBDT",
        "params": lambda d: {"dateCourbe": d.isoformat()},
    },
}


def run_daily_source(name, data_dir, start, end, deadline, log, client_factory=BamClient):
    cfg = SOURCES[name]
    out = data_dir / name
    todo = [d for d in weekdays(start, end)
            if not (out / str(d.year) / f"{d.isoformat()}.json").exists()]
    todo.reverse()  # most recent first: the dashboard is useful early
    stats = {"todo": len(todo), "saved": 0, "empty_recent": 0, "calls": 0, "stopped": None}
    if not todo:
        log[name] = stats
        return
    client = client_factory(cfg["key"])
    for d in todo:
        if time.time() > deadline:
            stats["stopped"] = "time budget reached"
            break
        try:
            rows = client.get(cfg["path"], cfg["params"](d))
        except (QuotaExceeded, ApiError) as e:
            stats["stopped"] = str(e)
            break
        if not rows and (end - d).days < RECENT_DAYS:
            stats["empty_recent"] += 1
            continue
        write_atomic(out / str(d.year) / f"{d.isoformat()}.json", rows)
        stats["saved"] += 1
    stats["calls"] = client.calls
    log[name] = stats


def run_policy(data_dir, start, end, deadline, log, client_factory=BamClient):
    out = data_dir / "policy"
    stats = {"saved": 0, "calls": 0, "stopped": None}
    years = range(start.year, end.year + 1)
    # past years are final; the current and previous year are refreshed
    todo = [y for y in years
            if y >= end.year - 1 or not (out / f"{y}.json").exists()]
    if not todo:
        log["policy"] = stats
        return
    client = client_factory("BAM_KEY_ADJU")
    for y in todo:
        if time.time() > deadline:
            stats["stopped"] = "time budget reached"
            break
        try:
            rows = client.get("/adju/Version1/api/GenTELADJ", {
                "dateAdjudicationDu": f"{y}-01-01",
                "dateAdjudicationAu": min(date(y, 12, 31), end).isoformat(),
            })
        except (QuotaExceeded, ApiError) as e:
            stats["stopped"] = str(e)
            break
        write_atomic(out / f"{y}.json", rows)
        stats["saved"] += 1
    stats["calls"] = client.calls
    log["policy"] = stats


def coverage(data_dir: Path) -> dict:
    """Counts only (no values), safe to publish."""
    report = {}
    for name in ("fx", "curve"):
        per_year = {}
        for f in sorted((data_dir / name).glob("*/*.json")):
            y = f.parent.name
            rows = json.loads(f.read_text(encoding="utf-8"))
            c = per_year.setdefault(y, {"days": 0, "days_with_data": 0})
            c["days"] += 1
            c["days_with_data"] += bool(rows)
        files = sorted((data_dir / name).glob("*/*.json"))
        report[name] = {
            "first_day": files[0].stem if files else None,
            "last_day": files[-1].stem if files else None,
            "per_year": per_year,
        }
    pol = sorted((data_dir / "policy").glob("*.json"))
    report["policy"] = {f.stem: len(json.loads(f.read_text(encoding="utf-8"))) for f in pol}
    return report


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--data-dir", default="data/raw", type=Path)
    p.add_argument("--start", default="2015-01-01")
    p.add_argument("--end", default=date.today().isoformat())
    p.add_argument("--sources", default="fx,curve,policy")
    p.add_argument("--budget-minutes", type=float, default=330)
    p.add_argument("--status-file", type=Path, default=None,
                   help="write run stats and coverage (counts only) as JSON")
    args = p.parse_args(argv)

    start, end = date.fromisoformat(args.start), date.fromisoformat(args.end)
    deadline = time.time() + args.budget_minutes * 60
    log: dict = {}
    threads = []
    for name in args.sources.split(","):
        if name == "policy":
            t = threading.Thread(target=run_policy, args=(args.data_dir, start, end, deadline, log))
        else:
            t = threading.Thread(target=run_daily_source,
                                 args=(name, args.data_dir, start, end, deadline, log))
        t.start()
        threads.append(t)
    for t in threads:
        t.join()

    for name, stats in log.items():
        print(f"{name:7s} {stats}")
    if args.status_file:
        write_atomic(args.status_file, {
            "run_end": end.isoformat(),
            "last_run": log,
            "coverage": coverage(args.data_dir),
        })
    # A refused key must be visible as a red run in GitHub Actions.
    bad = [n for n, s in log.items() if (s.get("stopped") or "").startswith("HTTP 401")]
    if bad:
        raise SystemExit(f"API key refused for: {', '.join(bad)}")

if __name__ == "__main__":
    main()
