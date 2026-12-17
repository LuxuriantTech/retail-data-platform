select 1 as missing_quarantine
where (
    select count(*) from {{ ref('mart_data_quality_incidents') }}
) < 1
