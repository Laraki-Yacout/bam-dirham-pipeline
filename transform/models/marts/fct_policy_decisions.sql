-- Changes of the policy rate, as seen in the 7-day advance rate.
with d as (
    select day, policy_rate_pct, lag(policy_rate_pct) over (order by day) as previous_rate_pct
    from {{ ref('int_policy_rate_daily') }}
)
select
    day as effective_date,
    previous_rate_pct,
    policy_rate_pct as new_rate_pct,
    round((policy_rate_pct - previous_rate_pct) * 100) as change_bp
from d
where previous_rate_pct is not null and policy_rate_pct <> previous_rate_pct
