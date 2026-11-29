"""Answer the project's questions from the marts and write summary.json.

1. Where is the dirham in its band, and has it come close to the limits?
2. Did the volatility of the dirham change after 2 January 2024, when the
   reference rate started to be computed from real interbank trades?
   (natural experiment, with robustness checks and placebo dates)
3. How do Treasury yields follow the policy rate?
"""

import math
from datetime import date

import duckdb
import pandas as pd
from scipy import stats

REFORM = pd.Timestamp("2024-01-02")


def vol_test(daily: pd.DataFrame, column: str, cut: pd.Timestamp, months: int,
             skip_days_after: int = 0) -> dict:
    """Compare the daily sd of `column` in `months` before vs after `cut`."""
    before = daily[(daily.rate_date < cut) &
                   (daily.rate_date >= cut - pd.DateOffset(months=months))][column].dropna()
    start_after = cut + pd.Timedelta(days=skip_days_after)
    after = daily[(daily.rate_date >= start_after) &
                  (daily.rate_date < cut + pd.DateOffset(months=months))][column].dropna()
    if len(before) < 20 or len(after) < 20:
        return {"months": months, "n_before": len(before), "n_after": len(after), "ratio": None}
    sd_b, sd_a = before.std(), after.std()
    p = stats.levene(before, after, center="median").pvalue  # Brown-Forsythe
    return {"months": months, "n_before": int(len(before)), "n_after": int(len(after)),
            "sd_before": round(float(sd_b), 5), "sd_after": round(float(sd_a), 5),
            "ratio": round(float(sd_a / sd_b), 3), "p_value": round(float(p), 5)}


def analyze(db_path: str) -> dict:
    con = duckdb.connect(db_path, read_only=True)
    daily = con.sql("select * from fct_band_position_daily order by rate_date").df()
    daily["rate_date"] = pd.to_datetime(daily.rate_date)
    cal = con.sql("select * from int_band_calibration").df()
    check = con.sql("select * from fct_band_model_check").df()
    decisions = con.sql("select * from fct_policy_decisions order by effective_date").df()
    rates = con.sql("select * from fct_rates_monthly order by month").df()

    sel = cal[cal.is_selected].iloc[0]
    summary = {"generated_on": date.today().isoformat()}
    summary["calibration"] = {
        "fit_used": sel.fit,
        "n_official_observations": int(sel.n_observations),
        "r2": round(float(sel.r2), 5) if pd.notna(sel.r2) else None,
        "implied_r_usd": round(float(sel.implied_r_usd), 4) if pd.notna(sel.implied_r_usd) else None,
        "implied_r_eur": round(float(sel.implied_r_eur), 4) if pd.notna(sel.implied_r_eur) else None,
        "mean_abs_error_central_pct": round(float(check.model_error_pct.abs().mean()), 4) if len(check) else None,
        "max_abs_error_central_pct": round(float(check.model_error_pct.abs().max()), 4) if len(check) else None,
        "other_fits": {
            r.fit: {"n": int(r.n_observations),
                    "implied_r_usd": None if pd.isna(r.implied_r_usd) else round(float(r.implied_r_usd), 4),
                    "implied_r_eur": None if pd.isna(r.implied_r_eur) else round(float(r.implied_r_eur), 4)}
            for r in cal.itertuples() if not r.is_selected},
    }

    band5 = daily[daily.regime == "band_5"]
    last = daily.iloc[-1] if len(daily) else None
    summary["band_position"] = {
        "last_date": None if last is None else last.rate_date.date().isoformat(),
        "last_position": None if last is None else round(float(last.position_in_band), 3),
        "last_deviation_pct": None if last is None else round(float(last.deviation_pct), 3),
        "since_2020_min_position": round(float(band5.position_in_band.min()), 3) if len(band5) else None,
        "since_2020_max_position": round(float(band5.position_in_band.max()), 3) if len(band5) else None,
        "since_2020_share_days_outer_quarter": round(float((band5.position_in_band.abs() > 0.75).mean()), 4) if len(band5) else None,
        "per_year": {
            str(y): {"avg": round(float(g.position_in_band.mean()), 3),
                     "min": round(float(g.position_in_band.min()), 3),
                     "max": round(float(g.position_in_band.max()), 3)}
            for y, g in daily.groupby(daily.rate_date.dt.year)},
    }

    main = vol_test(daily, "deviation_change_pp", REFORM, 12)
    robustness = {
        "window_6_months": vol_test(daily, "deviation_change_pp", REFORM, 6),
        "window_24_months": vol_test(daily, "deviation_change_pp", REFORM, 24),
        "skip_first_month": vol_test(daily, "deviation_change_pp", REFORM, 12, skip_days_after=31),
        "eur_mad_returns": vol_test(daily, "eur_mad_return_pct", REFORM, 12),
        "usd_mad_returns": vol_test(daily, "usd_mad_return_pct", REFORM, 12),
        "control_eur_usd_returns": vol_test(daily, "eur_usd_return_pct", REFORM, 12),
        "placebo_2023_01_02": vol_test(daily, "deviation_change_pp", pd.Timestamp("2023-01-02"), 12),
        "placebo_2022_01_03": vol_test(daily, "deviation_change_pp", pd.Timestamp("2022-01-03"), 12),
    }
    ctrl = robustness["control_eur_usd_returns"].get("ratio")
    summary["reform_2024_volatility"] = {
        "measure": "sd of the daily change in the dirham's deviation from its central rate (pp)",
        "main_12_months": main,
        "robustness": robustness,
        "ratio_net_of_eur_usd": round(main["ratio"] / ctrl, 3) if main.get("ratio") and ctrl else None,
    }

    r = rates.dropna(subset=["policy_rate_avg_pct", "yield_3m_pct"])
    summary["rates"] = {
        "policy_changes": int(len(decisions)),
        "decisions": [{"date": str(pd.Timestamp(d.effective_date).date()), "from": d.previous_rate_pct,
                       "to": d.new_rate_pct, "bp": int(d.change_bp)} for d in decisions.itertuples()],
        "corr_3m_yield_policy_rate_monthly": round(float(r.yield_3m_pct.corr(r.policy_rate_avg_pct)), 3) if len(r) > 3 else None,
        "avg_spread_3m_policy_pp": round(float(r.spread_3m_policy_pp.mean()), 3) if len(r) else None,
        "last_month": None if rates.empty else str(pd.Timestamp(rates.month.iloc[-1]).date()),
        "last_slope_10y_3m_pp": None if rates.empty or pd.isna(rates.slope_10y_3m_pp.iloc[-1])
                               else round(float(rates.slope_10y_3m_pp.iloc[-1]), 3),
    }

    def clean(o):
        if isinstance(o, float) and math.isnan(o):
            return None
        if isinstance(o, dict):
            return {k: clean(v) for k, v in o.items()}
        if isinstance(o, list):
            return [clean(v) for v in o]
        return o
    return clean(summary)
