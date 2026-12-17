select
    offer_id,
    snapshot_date,
    min(on_hand)::integer as minimum_on_hand,
    round(avg(on_hand), 2) as average_on_hand,
    count(*)::bigint as source_events
from {{ ref('stg_stock') }}
group by offer_id, snapshot_date
