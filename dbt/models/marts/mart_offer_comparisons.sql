select
    base.id as base_id,
    alternative.id as alternative_id,
    base.variant as base_variant,
    alternative.variant as alternative_variant,
    base.price_cents as base_price_cents,
    alternative.price_cents as alternative_price_cents,
    base.price_cents - alternative.price_cents as savings_cents
from {{ ref('mart_purchase_offers') }} as base
inner join {{ ref('mart_purchase_offers') }} as alternative
    on base.product_key = alternative.product_key
    and base.id <> alternative.id
    and alternative.price_cents < base.price_cents
