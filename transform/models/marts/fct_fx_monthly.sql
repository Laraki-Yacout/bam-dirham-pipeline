-- Monthly view of rates, band position and volatility (published aggregates).
select
    date_trunc('month', rate_date)::date as month,
    any_value(regime) as regime,
    count(*) as n_days,
    avg(eur_mad) as eur_mad_avg,
    avg(usd_mad) as usd_mad_avg,
    avg(eur_usd) as eur_usd_avg,
    avg(position_in_band) as position_avg,
    min(position_in_band) as position_min,
    max(position_in_band) as position_max,
    stddev_samp(deviation_change_pp) as deviation_change_sd_pp,
    stddev_samp(eur_mad_return_pct) as eur_mad_return_sd_pct,
    stddev_samp(usd_mad_return_pct) as usd_mad_return_sd_pct,
    stddev_samp(eur_usd_return_pct) as eur_usd_return_sd_pct,
    bool_and(after_reform) as after_reform
from {{ ref('fct_band_position_daily') }}
group by 1
