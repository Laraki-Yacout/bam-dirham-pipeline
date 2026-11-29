-- Treasury bond secondary-market yield curve: one row per traded line.
with src as (
    select *
    from read_json(
        '{{ var("raw_dir") }}/curve/*/*.json',
        format = 'array', filename = true,
        columns = {'dateCourbe': 'VARCHAR', 'dateEcheance': 'VARCHAR', 'dateValeur': 'VARCHAR',
                   'tmp': 'DOUBLE', 'volume': 'DOUBLE'}
    )
), typed as (
    select
        cast(regexp_extract(filename, '(\d{4}-\d{2}-\d{2})\.json$', 1) as date) as curve_date,
        cast(left(dateEcheance, 10) as date) as maturity_date,
        tmp as yield_pct,
        volume as volume_mdh
    from src
    where tmp is not null and dateEcheance is not null
)
select
    *,
    datediff('day', curve_date, maturity_date) / 365.25 as maturity_years
from typed
where maturity_date > curve_date
