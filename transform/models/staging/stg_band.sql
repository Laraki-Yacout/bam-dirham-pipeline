-- Official USD/MAD fluctuation band (today's page and archived copies).
select
    cast(date as date) as band_date,
    lower as lower_limit,
    upper as upper_limit,
    central as central_rate,
    half_width_pct,
    source
from read_json(
    '{{ var("raw_dir") }}/band/*.json',
    format = 'auto',
    columns = {'date': 'VARCHAR', 'lower': 'DOUBLE', 'upper': 'DOUBLE', 'central': 'DOUBLE',
               'half_width_pct': 'DOUBLE', 'source': 'VARCHAR'}
)
