"""Write the published outputs: aggregated or computed tables only.

Raw daily exchange rates are not republished (Bank Al-Maghrib's data
charter governs reuse); the daily file carries computed indicators only.
"""

import argparse
import json
from pathlib import Path

import duckdb

from analyze import analyze

EXPORTS = {
    "band_position_daily.csv": """
        select rate_date, regime, half_width_pct,
               round(central_rate_model, 4) as central_rate_model,
               round(lower_limit_model, 4) as lower_limit_model,
               round(upper_limit_model, 4) as upper_limit_model,
               round(deviation_pct, 4) as deviation_pct,
               round(position_in_band, 4) as position_in_band,
               after_reform
        from fct_band_position_daily order by rate_date""",
    "fx_monthly.csv": "select * from fct_fx_monthly order by month",
    "rates_monthly.csv": "select * from fct_rates_monthly order by month",
    "policy_decisions.csv": "select * from fct_policy_decisions order by effective_date",
    "band_calibration.csv": "select * from int_band_calibration order by fit",
    "band_model_check.csv": "select * from fct_band_model_check order by band_date",
}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--db", default="data/warehouse.duckdb")
    p.add_argument("--out", type=Path, default=Path("exports"))
    args = p.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(args.db, read_only=True)
    for name, sql in EXPORTS.items():
        tmp = args.out / (name + ".tmp")
        con.sql(sql).df().to_csv(tmp, index=False, float_format="%.6g")
        tmp.replace(args.out / name)
    con.close()
    summary = analyze(args.db)
    tmp = args.out / "summary.json.tmp"
    tmp.write_text(json.dumps(summary, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    tmp.replace(args.out / "summary.json")
    print(f"exports written to {args.out}/")
    return summary


if __name__ == "__main__":
    main()
