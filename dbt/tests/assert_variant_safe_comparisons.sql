select *
from {{ ref('mart_offer_comparisons') }}
where base_variant <> alternative_variant
