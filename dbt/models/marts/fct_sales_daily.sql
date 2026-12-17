select
    offer_id,
    sold_on,
    sum(units)::bigint as units,
    sum(revenue_cents)::bigint as revenue_cents,
    count(*)::bigint as source_events
from {{ ref('stg_sales') }}
group by offer_id, sold_on
