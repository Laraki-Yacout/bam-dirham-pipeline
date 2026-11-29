-- The dirham cannot trade outside its band. A position far beyond +/-1
-- means the calibration of the central rate is wrong.
select rate_date, position_in_band
from {{ ref('fct_band_position_daily') }}
where abs(position_in_band) > 1.5
