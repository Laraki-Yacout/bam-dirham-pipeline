-- Each official band observation, with the EUR/USD cross rate known when it
-- was set (last fixing strictly before the band date: the band is published
-- at the market opening, before that day's rates).
select
    b.band_date,
    b.central_rate,
    b.lower_limit,
    b.upper_limit,
    b.half_width_pct,
    f.rate_date as fx_date_used,
    f.eur_usd
from {{ ref('stg_band') }} as b
asof join {{ ref('int_fx_daily') }} as f
    on f.rate_date < b.band_date
where datediff('day', f.rate_date, b.band_date) <= 7
