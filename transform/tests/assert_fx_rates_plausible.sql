-- Dirham rates outside these wide ranges would mean a parsing or unit error.
select *
from {{ ref('int_fx_daily') }}
where eur_mad not between 8 and 14
   or usd_mad not between 7 and 13
