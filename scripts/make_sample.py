"""Generate simulated raw data with KNOWN properties, in the same layout as
the real API files, to test the whole method end to end.

Known truth (written to truth.json):
- the two basket reference rates of the central-rate formula,
- the daily volatility of the dirham's deviation from its central rate,
  which rises by a known factor on 2 January 2024 (reference-rate reform),
- the policy rate path.
The pipeline must recover them; run_pipeline.py --sample checks it.
"""

import argparse
import json
import math
import random
from datetime import date, timedelta
from pathlib import Path

TRUE_R_USD = 9.00
TRUE_R_EUR = 11.58
VOL_BEFORE = 0.0010        # daily sd of the deviation shock (fraction)
VOL_FACTOR_2024 = 1.40     # +40% after the reform
REFORM = date(2024, 1, 2)
REGIMES = [(date(2015, 1, 1), 0.3), (date(2018, 1, 15), 2.5), (date(2020, 3, 9), 5.0)]
POLICY_PATH = [(date(2015, 1, 1), 2.50), (date(2016, 3, 22), 2.25), (date(2020, 3, 17), 2.00),
               (date(2020, 6, 16), 1.50), (date(2022, 9, 27), 2.00), (date(2022, 12, 20), 2.50),
               (date(2023, 3, 21), 3.00), (date(2024, 6, 25), 2.75), (date(2024, 12, 17), 2.50),
               (date(2025, 3, 18), 2.25)]


def half_width(d):
    return [h for start, h in REGIMES if d >= start][-1]


def policy_rate(d):
    return [r for start, r in POLICY_PATH if d >= start][-1]


def central(eur_usd):
    return 1 / (0.4 / TRUE_R_USD + 0.6 * eur_usd / TRUE_R_EUR)


def dump(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=Path("data/sample/raw"))
    p.add_argument("--start", default="2015-01-01")
    p.add_argument("--end", default="2026-11-27")
    p.add_argument("--seed", type=int, default=7)
    args = p.parse_args(argv)
    rng = random.Random(args.seed)
    start, end = date.fromisoformat(args.start), date.fromisoformat(args.end)

    log_x, dev = math.log(1.20), 0.0
    prev_x = 1.20
    d = start
    band_days = 0
    while d <= end:
        if d.weekday() >= 5:
            d += timedelta(days=1)
            continue
        # EUR/USD: random walk with mild pull towards 1.10
        log_x += 0.004 * rng.gauss(0, 1) - 0.002 * (log_x - math.log(1.10))
        x = math.exp(log_x)
        h = half_width(d) / 100
        vol = VOL_BEFORE * (VOL_FACTOR_2024 if d >= REFORM else 1.0) * (0.15 if h < 0.01 else 1)
        dev = 0.985 * dev + vol * rng.gauss(0, 1)
        dev = max(-0.95 * h, min(0.95 * h, dev))
        c = central(x)
        usd = c * (1 + dev)
        eur = usd * x
        gbp = usd * 1.27
        holiday = (d.month, d.day) in {(1, 1), (5, 1), (7, 30), (11, 18), (12, 25)}
        if d.year >= 2019:
            fx = [] if holiday else [
                {"date": f"{d}T12:30:00", "libDevise": cur, "moyen": round(v, 4), "uniteDevise": 1}
                for cur, v in (("EUR", eur), ("USD", usd), ("GBP", gbp))]
        else:
            fx = [] if holiday else [
                {"date": f"{d}T14:00:00", "libDevise": cur, "achat": round(v * 0.997, 4),
                 "vente": round(v * 1.003, 4), "uniteDevise": 1}
                for cur, v in (("EUR", eur), ("USD", usd), ("GBP", gbp))]
        dump(args.out / "fx" / str(d.year) / f"{d}.json", fx)

        # Official band: archived on some days only, set on the previous day's EUR/USD
        if d >= date(2018, 1, 15) and rng.random() < 0.12 and not holiday:
            c_pub = central(prev_x) * (1 + rng.gauss(0, 0.0003))
            hw = half_width(d)
            dump(args.out / "band" / f"{d}.json", {
                "date": str(d), "lower": round(c_pub * (1 - hw / 100), 4),
                "upper": round(c_pub * (1 + hw / 100), 4), "central": round(c_pub, 6),
                "half_width_pct": hw, "source": "simulated"})
            band_days += 1

        # Yield curve: ~10 traded lines around a policy-rate-anchored curve
        pr = policy_rate(d)
        pts = []
        if not holiday and rng.random() > 0.15:
            for _ in range(10):
                t = rng.choice([0.1, 0.3, 0.6, 1, 1.5, 2, 3, 5, 7, 10, 15, 20, 30]) * (0.9 + 0.2 * rng.random())
                y = pr + 0.25 + 1.3 * (1 - math.exp(-t / 6)) + rng.gauss(0, 0.04)
                pts.append({"dateCourbe": str(d), "dateValeur": str(d),
                            "dateEcheance": str(d + timedelta(days=round(t * 365.25))),
                            "tmp": round(y, 3), "volume": round(50 * rng.random(), 2)})
        dump(args.out / "curve" / str(d.year) / f"{d}.json", pts)
        prev_x = x
        d += timedelta(days=1)

    # Policy operations: weekly 7-day advances at the policy rate
    for year in range(start.year, end.year + 1):
        ops = []
        d = date(year, 1, 1)
        while d <= min(date(year, 12, 31), end):
            if d.weekday() == 2:
                ops.append({"dateAdjudication": str(d), "dateValeur": str(d + timedelta(days=1)),
                            "dateEcheance": str(d + timedelta(days=8)),
                            "instrument": "avances à 7 jours", "mntDemande": 50000.0,
                            "mntServi": 50000.0, "taux": policy_rate(d)})
            d += timedelta(days=1)
        dump(args.out / "policy" / f"{year}.json", ops)

    truth = {"r_usd": TRUE_R_USD, "r_eur": TRUE_R_EUR, "vol_factor_2024": VOL_FACTOR_2024,
             "policy_changes": sum(1 for s, _ in POLICY_PATH if s > start),
             "band_observations": band_days}
    dump(args.out.parent / "truth.json", truth)
    print("sample written:", truth)


if __name__ == "__main__":
    main()
