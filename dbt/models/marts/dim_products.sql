with ranked as (
    select
        product_key,
        brand,
        variant,
        pack,
        quantity,
        unit,
        row_number() over (
            partition by product_key
            order by observed_at desc, id
        ) as product_rank
    from {{ ref('int_offer_versions') }}
)

select product_key, brand, variant, pack, quantity, unit
from ranked
where product_rank = 1
