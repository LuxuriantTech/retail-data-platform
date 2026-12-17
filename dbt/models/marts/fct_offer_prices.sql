select
    id,
    product_key,
    supplier,
    name,
    brand,
    variant,
    pack,
    quantity,
    unit,
    price_cents,
    observed_at,
    source_file,
    source_line,
    run_id,
    ingested_at
from {{ ref('int_offer_versions') }}
