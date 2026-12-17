select 1 as invalid_history_count
where (
    select count(*) from {{ ref('fct_offer_prices') }} where id = 'a1'
) <> 2
