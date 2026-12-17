with expected (
    id, supplier, name, brand, variant, pack, quantity, unit, price_cents, source
) as (
    values
        ('a1', 'Atlas', 'Cola Original 6 x 330 ml', 'Nova', 'original', 6, 330, 'ml', 450, 'atlas.csv:2'),
        ('b1', 'Boreal', 'Cola Classic 33 cl pack de 6', 'Nova', 'original', 6, 330, 'ml', 420, 'boreal.json:1'),
        ('c1', 'Cedar', 'Cola Zero 6 x 330 ml', 'Nova', 'zero', 6, 330, 'ml', 390, 'cedar.csv:2')
), actual as (
    select id, supplier, name, brand, variant, pack, quantity, unit, price_cents, source
    from {{ ref('mart_purchase_offers') }}
    where id in ('a1', 'b1', 'c1')
)

select * from expected
except
select * from actual
