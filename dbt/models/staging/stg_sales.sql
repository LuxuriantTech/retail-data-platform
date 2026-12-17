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
    where record_type = 'sale'
)

select
    payload ->> 'sale_id' as sale_id,
    payload ->> 'offer_id' as offer_id,
    (payload ->> 'sold_on')::date as sold_on,
    (payload ->> 'units')::integer as units,
    (payload ->> 'revenue_cents')::integer as revenue_cents,
    source_file,
    source_line,
    run_id,
    ingested_at,
    event_id
from ranked
where business_rank = 1
