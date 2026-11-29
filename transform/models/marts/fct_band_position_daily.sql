-- Where the dirham sits in its fluctuation band, every business day since
-- the band was widened to +/-2.5% (January 2018).
-- deviation_pct > 0: more dirhams per dollar than the central rate, i.e. a
-- weaker dirham; position_in_band = +1 at the weak limit, -1 at the strong one.
with cal as (
    select alpha, beta from {{ ref('int_band_calibration') }} where is_selected
), fx as (
    select f.*, r.regime, r.half_width_pct
    from {{ ref('int_fx_daily') }} as f
    join {{ ref('exchange_regimes') }} as r
        on f.rate_date between r.start_date and r.end_date
    where r.regime <> 'fixed_peg'
), pos as (
    select
        fx.rate_date,
        fx.regime,
        fx.half_width_pct,
        fx.quote_type,
        fx.eur_mad,
        fx.usd_mad,
        fx.eur_usd,
        1 / (cal.alpha + cal.beta * fx.eur_usd) as central_rate_model
    from fx cross join cal
)
select
    rate_date,
    regime,
    half_width_pct,
    quote_type,
    eur_mad,
    usd_mad,
    eur_usd,
    central_rate_model,
    central_rate_model * (1 - half_width_pct / 100) as lower_limit_model,
    central_rate_model * (1 + half_width_pct / 100) as upper_limit_model,
    (usd_mad / central_rate_model - 1) * 100 as deviation_pct,
    (usd_mad / central_rate_model - 1) * 100 / half_width_pct as position_in_band,
    case
        when lag(regime) over w = regime
             and datediff('day', lag(rate_date) over w, rate_date) <= 5
        then (usd_mad / central_rate_model - 1) * 100
             - (lag(usd_mad) over w / lag(central_rate_model) over w - 1) * 100
    end as deviation_change_pp,
    case
        when lag(regime) over w = regime
             and datediff('day', lag(rate_date) over w, rate_date) <= 5
        then ln(eur_mad / lag(eur_mad) over w) * 100
    end as eur_mad_return_pct,
    case
        when lag(regime) over w = regime
             and datediff('day', lag(rate_date) over w, rate_date) <= 5
        then ln(usd_mad / lag(usd_mad) over w) * 100
    end as usd_mad_return_pct,
    case
        when lag(regime) over w = regime
             and datediff('day', lag(rate_date) over w, rate_date) <= 5
        then ln(eur_usd / lag(eur_usd) over w) * 100
    end as eur_usd_return_pct,
    rate_date >= cast('{{ var("reform_date") }}' as date) as after_reform
from pos
window w as (order by rate_date)
