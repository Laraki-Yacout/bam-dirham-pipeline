-- One row per day and currency: dirhams for one unit of foreign currency.
-- Up to 2018 the API gives buy/sell rates (we take the middle),
-- from 2019 it gives a single average reference rate.
with src as (
    select *
    from read_json(
        '{{ var("raw_dir") }}/fx/*/*.json',
        format = 'array', filename = true,
        columns = {'date': 'VARCHAR', 'libDevise': 'VARCHAR', 'moyen': 'DOUBLE',
                   'achat': 'DOUBLE', 'vente': 'DOUBLE', 'uniteDevise': 'DOUBLE'}
    )
)
select
    cast(regexp_extract(filename, '(\d{4}-\d{2}-\d{2})\.json$', 1) as date) as rate_date,
    upper(trim(libDevise)) as currency,
    coalesce(moyen, (achat + vente) / 2) / coalesce(nullif(uniteDevise, 0), 1) as mad_per_unit,
    case when moyen is not null then 'reference_average' else 'buy_sell_middle' end as quote_type
from src
where coalesce(moyen, achat, vente) is not null
