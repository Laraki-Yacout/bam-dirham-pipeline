-- How well the calibrated formula reproduces each official central rate.
with cal as (
    select alpha, beta from {{ ref('int_band_calibration') }} where is_selected
)
select
    o.band_date,
    o.half_width_pct,
    o.central_rate as central_rate_official,
    1 / (cal.alpha + cal.beta * o.eur_usd) as central_rate_model,
    (1 / (cal.alpha + cal.beta * o.eur_usd) / o.central_rate - 1) * 100 as model_error_pct
from {{ ref('int_band_observations') }} as o
cross join cal
