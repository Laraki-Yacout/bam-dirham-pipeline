-- EUR/MAD, USD/MAD and the implied EUR/USD cross rate, one row per day.
select
    rate_date,
    max(case when currency = 'EUR' then mad_per_unit end) as eur_mad,
    max(case when currency = 'USD' then mad_per_unit end) as usd_mad,
    max(case when currency = 'EUR' then mad_per_unit end)
        / max(case when currency = 'USD' then mad_per_unit end) as eur_usd,
    any_value(quote_type) as quote_type
from {{ ref('stg_fx_rates') }}
where currency in ('EUR', 'USD')
group by rate_date
having count(distinct currency) = 2
