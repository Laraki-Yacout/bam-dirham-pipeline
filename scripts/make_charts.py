"""Draw the README charts from the exported CSV files."""

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

REFORM = pd.Timestamp("2024-01-02")
INK, MUTED, ACCENT, ACCENT2, GRID = "#1f2933", "#7b8794", "#c0392b", "#2f6fa7", "#e4e7eb"


def style(ax, title):
    ax.set_title(title, loc="left", fontsize=12, color=INK, pad=12)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_color(MUTED)
    ax.spines["bottom"].set_color(MUTED)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))


def band_chart(exports: Path, out: Path):
    d = pd.read_csv(exports / "band_position_daily.csv", parse_dates=["rate_date"])
    d = d[d.position_in_band.notna()]
    if d.empty:
        print("band chart skipped: calibration not available yet")
        return
    fig, ax = plt.subplots(figsize=(10, 4.2))
    ax.plot(d.rate_date, d.position_in_band, color=ACCENT2, linewidth=0.9)
    ax.axhline(1, color=ACCENT, linestyle="--", linewidth=1)
    ax.axhline(-1, color=ACCENT, linestyle="--", linewidth=1)
    ax.axhline(0, color=MUTED, linewidth=0.8)
    ax.axvline(pd.Timestamp("2020-03-09"), color=MUTED, linestyle=":", linewidth=1)
    ax.text(pd.Timestamp("2020-03-20"), 1.05, "band widened to ±5%", color=MUTED, fontsize=8, va="bottom")
    ax.text(d.rate_date.min(), 1.02, "weak limit", color=ACCENT, fontsize=8, va="bottom")
    ax.text(d.rate_date.min(), -1.02, "strong limit", color=ACCENT, fontsize=8, va="top")
    ax.set_ylim(-1.25, 1.25)
    ax.set_ylabel("position in band (−1 to +1)", color=MUTED, fontsize=9)
    style(ax, "Where the dirham sits in its fluctuation band")
    fig.tight_layout()
    fig.savefig(out / "band_position.png", dpi=150)
    plt.close(fig)


def volatility_chart(exports: Path, out: Path):
    m = pd.read_csv(exports / "fx_monthly.csv", parse_dates=["month"])
    m = m[(m.regime == "band_5") & m.deviation_change_sd_pp.notna()]
    if m.empty:
        print("volatility chart skipped: no data yet")
        return
    fig, ax = plt.subplots(figsize=(10, 3.8))
    colors = [ACCENT if a else ACCENT2 for a in m.after_reform]
    ax.bar(m.month, m.deviation_change_sd_pp, width=25, color=colors)
    ax.axvline(REFORM, color=INK, linestyle="--", linewidth=1)
    top = m.deviation_change_sd_pp.max()
    ax.set_ylim(0, top * 1.25)
    ax.text(REFORM - pd.Timedelta(days=15), top * 1.15,
            "2 Jan 2024: reference rate from real trades", fontsize=8, color=INK, ha="right")
    ax.set_ylabel("sd of daily change (pp)", color=MUTED, fontsize=9)
    style(ax, "Day-to-day volatility of the dirham against its basket")
    fig.tight_layout()
    fig.savefig(out / "volatility.png", dpi=150)
    plt.close(fig)


def rates_chart(exports: Path, out: Path):
    r = pd.read_csv(exports / "rates_monthly.csv", parse_dates=["month"])
    if r.empty:
        print("rates chart skipped: no data yet")
        return
    fig, ax = plt.subplots(figsize=(10, 3.8))
    ax.step(r.month, r.policy_rate_end_pct, where="post", color=INK, linewidth=1.6, label="policy rate")
    ax.plot(r.month, r.yield_3m_pct, color=ACCENT2, linewidth=1, label="3-month Treasury yield")
    ax.plot(r.month, r.yield_10y_pct, color=ACCENT, linewidth=1, label="10-year Treasury yield")
    ax.set_ylabel("%", color=MUTED, fontsize=9)
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    style(ax, "Treasury yields and the policy rate")
    fig.tight_layout()
    fig.savefig(out / "rates.png", dpi=150)
    plt.close(fig)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--exports", type=Path, default=Path("exports"))
    p.add_argument("--out", type=Path, default=Path("docs/charts"))
    args = p.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    band_chart(args.exports, args.out)
    volatility_chart(args.exports, args.out)
    rates_chart(args.exports, args.out)
    print(f"charts written to {args.out}/")


if __name__ == "__main__":
    main()
