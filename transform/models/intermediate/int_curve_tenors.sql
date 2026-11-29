-- Yield at standard maturities, by linear interpolation between traded lines.
-- No extrapolation: a tenor outside the traded range stays empty that day.
with pts as (
    select curve_date, round(maturity_years, 4) as m,
           -- volume-weighted when volumes exist, plain average otherwise
           coalesce(sum(yield_pct * volume_mdh) / nullif(sum(volume_mdh), 0), avg(yield_pct)) as y
    from {{ ref('stg_curve_points') }}
    group by all
), tenors as (
    select * from (values (0.25, '3M'), (1.0, '1Y'), (2.0, '2Y'), (5.0, '5Y'), (10.0, '10Y'))
        as t(tenor_years, tenor)
), bounds as (
    select
        p.curve_date, t.tenor, t.tenor_years,
        max(case when p.m <= t.tenor_years then p.m end) as m_lo,
        min(case when p.m >= t.tenor_years then p.m end) as m_hi
    from pts as p cross join tenors as t
    group by all
)
select
    b.curve_date,
    b.tenor,
    b.tenor_years,
    case
        when b.m_lo = b.m_hi then lo.y
        else lo.y + (hi.y - lo.y) * (b.tenor_years - b.m_lo) / (b.m_hi - b.m_lo)
    end as yield_pct
from bounds as b
join pts as lo on lo.curve_date = b.curve_date and lo.m = b.m_lo
join pts as hi on hi.curve_date = b.curve_date and hi.m = b.m_hi
