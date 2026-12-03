-- Fails (returns a row) for any order with more than one current version in the snapshot.
select
    orders_snapshot.order_id,
    count(*) as current_versions
from {{ ref('orders_snapshot') }} as orders_snapshot
where orders_snapshot.dbt_valid_to is null
group by orders_snapshot.order_id
having count(*) > 1
