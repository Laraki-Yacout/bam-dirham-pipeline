"""Run the whole pipeline: (ingest) -> dbt build -> exports -> charts.

    python scripts/run_pipeline.py --sample        # simulated data, checks the method
    python scripts/run_pipeline.py --skip-ingest   # real data already in data/raw
    python scripts/run_pipeline.py                 # real data, downloads first

--sample generates data with known properties and fails if the pipeline
does not recover them (basket reference rates, +40% volatility after the
2024 reform, no effect at placebo dates, number of policy-rate changes).
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def run(cmd, env=None):
    print("$", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run(cmd, check=True, cwd=ROOT, env=env)


def ensure_sources(raw: Path):
    """dbt reads files with glob patterns, which fail when nothing matches
    (e.g. no band page collected yet). An empty placeholder keeps the models
    valid; it adds no rows."""
    for pattern, placeholder in (("fx/*/*.json", "fx/0000/_placeholder.json"),
                                 ("curve/*/*.json", "curve/0000/_placeholder.json"),
                                 ("band/*.json", "band/_placeholder.json"),
                                 ("policy/*.json", "policy/_placeholder.json")):
        if not any(raw.glob(pattern)):
            path = raw / placeholder
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("[]", encoding="utf-8")
            print(f"no files for {pattern}: empty placeholder written")


def check_sample(summary: dict, truth: dict) -> list:
    problems = []
    cal = summary["calibration"]
    for key in ("r_usd", "r_eur"):
        got, want = cal[f"implied_{key}"], truth[key]
        if got is None or abs(got / want - 1) > 0.02:
            problems.append(f"{key}: got {got}, expected {want} (±2%)")
    vol = summary["reform_2024_volatility"]
    ratio = vol["main_12_months"]["ratio"]
    if ratio is None or abs(ratio / truth["vol_factor_2024"] - 1) > 0.12:
        problems.append(f"volatility ratio: got {ratio}, expected {truth['vol_factor_2024']} (±12%)")
    for placebo in ("placebo_2023_01_02", "placebo_2022_01_03"):
        r = vol["robustness"][placebo]["ratio"]
        if r is None or not 0.85 <= r <= 1.15:
            problems.append(f"{placebo}: ratio {r} should be close to 1")
    if summary["rates"]["policy_changes"] != truth["policy_changes"]:
        problems.append(f"policy changes: got {summary['rates']['policy_changes']}, "
                        f"expected {truth['policy_changes']}")
    return problems


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--sample", action="store_true")
    p.add_argument("--skip-ingest", action="store_true")
    args = p.parse_args(argv)
    py = sys.executable

    if args.sample:
        raw, db = ROOT / "data/sample/raw", ROOT / "data/sample.duckdb"
        exports, charts = ROOT / "data/sample/exports", ROOT / "data/sample/charts"
        run([py, "scripts/make_sample.py", "--out", raw])
    else:
        raw, db = ROOT / "data/raw", ROOT / "data/warehouse.duckdb"
        exports, charts = ROOT / "exports", ROOT / "docs/charts"
        if not args.skip_ingest:
            run([py, "-m", "ingestion.band", "--budget-minutes", "30"])
            run([py, "-m", "ingestion.ingest", "--status-file", "status/ingest_status.json"])

    ensure_sources(raw)
    env = {**os.environ, "BAM_RAW_DIR": str(raw), "BAM_DUCKDB": str(db)}
    run(["dbt", "build", "--project-dir", "transform", "--profiles-dir", "transform"], env=env)
    from export_marts import main as export_main
    summary = export_main(["--db", str(db), "--out", str(exports)])
    run([py, "scripts/make_charts.py", "--exports", exports, "--out", charts])

    if args.sample:
        truth = json.loads((raw.parent / "truth.json").read_text(encoding="utf-8"))
        problems = check_sample(summary, truth)
        if problems:
            print("SAMPLE CHECK FAILED:\n  " + "\n  ".join(problems))
            sys.exit(1)
        print("Sample check passed: the method recovers the known effects.")


if __name__ == "__main__":
    main()
