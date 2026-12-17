with changes as (
    select
        id,
        supplier,
        observed_at,
        price_cents,
        lag(price_cents) over (
            partition by id order by observed_at
        ) as previous_price_cents
    from {{ ref('fct_offer_prices') }}
), scored as (
    select
        *,
        round(
            100.0 * (price_cents - previous_price_cents)::numeric /
            nullif(previous_price_cents, 0),
            2
        ) as percent_change
    from changes
    where previous_price_cents is not null
)

select *
from scored
where abs(percent_change) >= 20
