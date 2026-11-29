-- Calibrate Bank Al-Maghrib's central-rate formula on the official limits:
--   1 USD = 1 / ( 0.4 / R_usd + 0.6 * EURUSD / R_eur )  MAD
-- so 1 / central = alpha + beta * EURUSD, a straight line we fit by least
-- squares. R_usd = 0.4 / alpha and R_eur = 0.6 / beta are the basket's fixed
-- reference rates, which the bank does not publish.
with fits as (
    select
        'band_5pct' as fit,
        count(*) as n_observations,
        min(band_date) as first_date,
        max(band_date) as last_date,
        regr_intercept(1 / central_rate, eur_usd) as alpha,
        regr_slope(1 / central_rate, eur_usd) as beta,
        regr_r2(1 / central_rate, eur_usd) as r2
    from {{ ref('int_band_observations') }}
    where half_width_pct = 5.0
    union all
    select
        'band_2_5pct', count(*), min(band_date), max(band_date),
        regr_intercept(1 / central_rate, eur_usd), regr_slope(1 / central_rate, eur_usd),
        regr_r2(1 / central_rate, eur_usd)
    from {{ ref('int_band_observations') }}
    where half_width_pct = 2.5
    union all
    select
        'all', count(*), min(band_date), max(band_date),
        regr_intercept(1 / central_rate, eur_usd), regr_slope(1 / central_rate, eur_usd),
        regr_r2(1 / central_rate, eur_usd)
    from {{ ref('int_band_observations') }}
)
select
    fit,
    n_observations,
    first_date,
    last_date,
    alpha,
    beta,
    r2,
    0.4 / nullif(alpha, 0) as implied_r_usd,
    0.6 / nullif(beta, 0) as implied_r_eur,
    -- the fit used downstream: the current +/-5% regime when it has enough points
    fit = case
        when (select count(*) from {{ ref('int_band_observations') }} where half_width_pct = 5.0) >= 10
            then 'band_5pct'
        else 'all'
    end as is_selected
from fits
