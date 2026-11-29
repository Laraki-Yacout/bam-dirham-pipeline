-- Policy rate in force each calendar day = rate of the latest 7-day advance.
with advances as (
    select auction_date, max(rate_pct) as rate_pct
    from {{ ref('stg_policy_operations') }}
    where instrument = 'advance_7d'
    group by auction_date
), days as (
    select cast(d as date) as day
    from range(
        (select min(auction_date) from advances),
        (select max(auction_date) from advances) + interval 1 day,
        interval 1 day
    ) as t(d)
)
select days.day, a.rate_pct as policy_rate_pct
from days
asof join advances as a on a.auction_date <= days.day
