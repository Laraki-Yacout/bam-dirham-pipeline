"""Probe the Bank Al-Maghrib APIs before building the pipeline.

For each endpoint, a few dates are requested to learn:
- whether the API answers from GitHub Actions runners,
- how far back the history goes,
- what fields the responses contain.

Keys are read from environment variables and never written anywhere.
The report keeps only status codes, field names and a tiny sample.
"""

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = "https://api.centralbankofmorocco.ma"
REPORT = Path("probe/report.json")

FX_DATES = ["2026-11-20", "2024-01-02", "2023-12-29", "2020-03-10",
            "2019-01-02", "2018-01-02", "2017-01-03", "2016-01-04", "2015-01-06"]
CURVE_DATES = ["2026-11-20", "2024-01-02", "2020-03-10", "2015-01-05", "2010-01-04"]

CALLS = [
    # (name, env var, path, params)
    *[(f"fx_virement_{d}", "BAM_KEY_COURS", "/cours/Version1/api/CoursVirement",
       {"date": f"{d}T17:00:00"}) for d in FX_DATES],
    ("fx_virement_dateonly_2026-11-20", "BAM_KEY_COURS",
     "/cours/Version1/api/CoursVirement", {"date": "2026-11-20"}),
    ("fx_virement_eur_2026-11-20", "BAM_KEY_COURS",
     "/cours/Version1/api/CoursVirement", {"libDevise": "EUR", "date": "2026-11-20T17:00:00"}),
    *[(f"curve_{d}", "BAM_KEY_TAUX", "/mo/Version1/api/CourbeBDT",
       {"dateCourbe": d}) for d in CURVE_DATES],
    ("policy_ops_2020_2026", "BAM_KEY_ADJU", "/adju/Version1/api/GenTELADJ",
     {"dateAdjudicationDu": "2020-01-01", "dateAdjudicationAu": "2026-11-20"}),
    ("policy_ops_2010_2012", "BAM_KEY_ADJU", "/adju/Version1/api/GenTELADJ",
     {"dateAdjudicationDu": "2010-01-01", "dateAdjudicationAu": "2012-12-31"}),
    ("policy_ops_7d_2024", "BAM_KEY_ADJU", "/adju/Version1/api/GenTELADJ",
     {"dateAdjudicationDu": "2024-01-01", "dateAdjudicationAu": "2024-12-31",
      "instrument": "AVANCES7J"}),
]

KEEP_HEADERS = ("content-type", "ratelimit", "rate-limit", "retry-after", "x-ratelimit")


def sample(name, rows):
    """Keep a very small sample: EUR/USD for FX, first rows otherwise."""
    if name.startswith("fx_"):
        picked = [r for r in rows if isinstance(r, dict)
                  and any(str(v).upper() in ("EUR", "USD") for v in r.values())]
        return picked[:2] or rows[:2]
    return rows[:3]


def call(name, env_var, path, params):
    key = os.environ.get(env_var, "").strip()
    url = f"{BASE}{path}?{urllib.parse.urlencode(params)}"
    entry = {"name": name, "url": url, "key_present": bool(key)}
    for attempt in range(3):
        entry = _request(entry, url, key)
        if entry.get("status") != 429:
            return entry
        wait = int(entry.get("headers", {}).get("Retry-After", "60")) + 2
        print(f"  rate limited, waiting {wait}s")
        time.sleep(wait)
    return entry


def _request(entry, url, key):
    entry = {k: entry[k] for k in ("name", "url", "key_present")}
    req = urllib.request.Request(url, headers={
        "Ocp-Apim-Subscription-Key": key,
        "Accept": "application/json",
        "User-Agent": "bam-dirham-pipeline/0.1",
    })
    start = time.time()
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            entry["status"] = resp.status
            headers = resp.headers
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        entry["status"] = e.code
        headers = e.headers
    except Exception as e:  # network-level failure (DNS, timeout, blocked IP)
        entry["status"] = None
        message = f"{type(e).__name__}: {e}"
        entry["error"] = message.replace(key, "***") if key else message
        return entry
    entry["seconds"] = round(time.time() - start, 2)
    entry["headers"] = {k: v for k, v in headers.items()
                        if k.lower().startswith(KEEP_HEADERS)}
    try:
        data = json.loads(body) if body.strip() else None
    except json.JSONDecodeError:
        entry["body_start"] = body[:300]
        return entry
    rows = data if isinstance(data, list) else ([data] if data else [])
    entry["n_rows"] = len(rows)
    entry["fields"] = sorted({k for r in rows if isinstance(r, dict) for k in r})
    entry["sample"] = sample(entry["name"], rows)
    if entry["status"] != 200:
        entry["body_start"] = body[:300]
    return entry


def main():
    results = []
    keys = [os.environ.get(v, "").strip() for v in ("BAM_KEY_COURS", "BAM_KEY_TAUX", "BAM_KEY_ADJU")]
    for name, env_var, path, params in CALLS:
        entry = call(name, env_var, path, params)
        # Safety net: never let a key reach the report, whatever the error text says.
        text = json.dumps(entry, ensure_ascii=False)
        if any(k and k in text for k in keys):
            entry = {"name": name, "status": entry.get("status"),
                     "error": "redacted: response or error contained a key"}
        print(f"{name:40s} status={entry.get('status')} rows={entry.get('n_rows')}")
        results.append(entry)
        time.sleep(13)  # the API allows only a few calls per minute
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps({
        "run_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "results": results,
    }, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
