-- Monetary policy operations (auctions) of Bank Al-Maghrib.
with src as (
    select *
    from read_json(
        '{{ var("raw_dir") }}/policy/*.json',
        format = 'array',
        columns = {'dateAdjudication': 'VARCHAR', 'dateValeur': 'VARCHAR', 'dateEcheance': 'VARCHAR',
                   'instrument': 'VARCHAR', 'mntDemande': 'DOUBLE', 'mntServi': 'DOUBLE', 'taux': 'DOUBLE'}
    )
)
select
    cast(left(dateAdjudication, 10) as date) as auction_date,
    cast(left(dateValeur, 10) as date) as value_date,
    cast(left(dateEcheance, 10) as date) as maturity_date,
    instrument as instrument_label,
    case
        when lower(instrument) like '%7 jours%' then 'advance_7d'
        when lower(instrument) like '%24%' then 'advance_24h'
        when lower(instrument) like '%réglage fin%' or lower(instrument) like '%reglage fin%' then 'fine_tuning'
        when lower(instrument) like '%prêt garanti%' or lower(instrument) like '%pret garanti%' then 'secured_loan'
        when lower(instrument) like '%long terme%' then 'long_term_repo'
        else 'other'
    end as instrument,
    mntDemande as amount_requested_mdh,
    mntServi as amount_allotted_mdh,
    taux as rate_pct
from src
where dateAdjudication is not null
