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
    where record_type = 'offer'
)

select
    payload ->> 'id' as id,
    payload ->> 'supplier' as supplier,
    payload ->> 'name' as name,
    payload ->> 'brand' as brand,
    payload ->> 'family' as family,
    payload ->> 'variant' as variant,
    (payload ->> 'pack')::integer as pack,
    (payload ->> 'quantity')::integer as quantity,
    payload ->> 'unit' as unit,
    (payload ->> 'price_cents')::integer as price_cents,
    (payload ->> 'observed_at')::timestamptz as observed_at,
    source_file,
    source_line,
    run_id,
    ingested_at,
    event_id
from ranked
where business_rank = 1
