with ranked as (
    select
        event_id,
        business_key,
        payload,
        source_file,
        source_line,
        run_id,
        ingested_at,
        row_number() over (
            partition by business_key
            order by ingested_at, source_file, source_line, event_id
        ) as business_rank
    from {{ source('raw', 'events') }}
    where record_type = 'stock'
)

select
    payload ->> 'stock_id' as stock_id,
    payload ->> 'offer_id' as offer_id,
    (payload ->> 'snapshot_date')::date as snapshot_date,
    (payload ->> 'on_hand')::integer as on_hand,
    source_file,
    source_line,
    run_id,
    ingested_at,
    event_id
from ranked
where business_rank = 1
