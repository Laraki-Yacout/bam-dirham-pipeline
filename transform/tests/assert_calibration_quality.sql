{{ config(severity = 'warn') }}
-- Warn when the selected fit explains the official central rates poorly
-- or rests on too few observations.
select *
from {{ ref('int_band_calibration') }}
where is_selected and (r2 < 0.95 or n_observations < 10)
