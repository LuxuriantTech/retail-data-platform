with ranked as (
    select
        *,
        row_number() over (
            partition by id
            order by observed_at desc, ingested_at desc, event_id
        ) as latest_rank
    from {{ ref('int_offer_versions') }}
)

select
    id,
    supplier,
    name,
    brand,
    variant,
    pack,
    quantity,
    unit,
    price_cents,
    source_file || ':' || source_line::text as source,
    product_key,
    observed_at
from ranked
where latest_rank = 1
