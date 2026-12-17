{{
    config(
        unique_key=['id', 'observed_at'],
        incremental_strategy='delete+insert'
    )
}}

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
    observed_at,
    -- Missing family codes may never merge two separate supplier references.
    md5(jsonb_build_array(
        lower(family), case when family is null then id end,
        lower(brand), lower(variant), pack, quantity, unit
    )::text) as product_key,
    source_file,
    source_line,
    run_id,
    ingested_at,
    event_id
from {{ ref('stg_offers') }}
{% if is_incremental() %}
where ingested_at > (
    select coalesce(max(ingested_at), '1970-01-01 00:00:00+00'::timestamptz)
    from {{ this }}
)
{% endif %}
