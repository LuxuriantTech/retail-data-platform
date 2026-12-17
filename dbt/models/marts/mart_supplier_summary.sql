with anomaly_counts as (
    select offer_id, count(*)::bigint as anomaly_count
    from {{ ref('mart_anomalies') }}
    group by offer_id
)

select
    offers.supplier,
    count(*)::bigint as offer_count,
    round(avg(offers.price_cents), 2) as average_price_cents,
    coalesce(sum(anomaly_counts.anomaly_count), 0)::bigint as anomaly_count
from {{ ref('mart_purchase_offers') }} as offers
left join anomaly_counts on anomaly_counts.offer_id = offers.id
group by offers.supplier
