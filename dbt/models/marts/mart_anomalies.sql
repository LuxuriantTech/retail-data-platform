select
    'price_change'::text as anomaly_type,
    observed_at::date as event_date,
    id as offer_id,
    case when abs(percent_change) >= 30 then 'haute' else 'moyenne' end as severity,
    'Variation de prix de ' || percent_change::text || '%' as detail,
    percent_change as metric_value
from {{ ref('mart_price_anomalies') }}

union all

select
    'stockout'::text as anomaly_type,
    snapshot_date as event_date,
    offer_id,
    'haute'::text as severity,
    'Stock disponible égal à zéro'::text as detail,
    on_hand::numeric as metric_value
from {{ ref('stg_stock') }}
where on_hand = 0

union all

select
    'sales_spike'::text as anomaly_type,
    sold_on as event_date,
    offer_id,
    'moyenne'::text as severity,
    'Volume unitaire inhabituel dans un événement'::text as detail,
    units::numeric as metric_value
from {{ ref('stg_sales') }}
where units >= 20
