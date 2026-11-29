-- Policy rate and Treasury yields by tenor, monthly averages.
with yields as (
    select
        date_trunc('month', curve_date)::date as month,
        avg(case when tenor = '3M' then yield_pct end) as yield_3m_pct,
        avg(case when tenor = '1Y' then yield_pct end) as yield_1y_pct,
        avg(case when tenor = '2Y' then yield_pct end) as yield_2y_pct,
        avg(case when tenor = '5Y' then yield_pct end) as yield_5y_pct,
        avg(case when tenor = '10Y' then yield_pct end) as yield_10y_pct,
        count(distinct curve_date) as curve_days
    from {{ ref('int_curve_tenors') }}
    group by 1
), policy as (
    select date_trunc('month', day)::date as month,
           avg(policy_rate_pct) as policy_rate_avg_pct,
           arg_max(policy_rate_pct, day) as policy_rate_end_pct
    from {{ ref('int_policy_rate_daily') }}
    group by 1
)
select
    coalesce(p.month, y.month) as month,
    p.policy_rate_avg_pct,
    p.policy_rate_end_pct,
    y.yield_3m_pct,
    y.yield_1y_pct,
    y.yield_2y_pct,
    y.yield_5y_pct,
    y.yield_10y_pct,
    y.yield_10y_pct - y.yield_3m_pct as slope_10y_3m_pp,
    y.yield_3m_pct - p.policy_rate_avg_pct as spread_3m_policy_pp,
    coalesce(y.curve_days, 0) as curve_days
from policy as p
full outer join yields as y on y.month = p.month
