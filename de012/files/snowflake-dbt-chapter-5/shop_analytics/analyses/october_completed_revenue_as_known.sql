-- October completed revenue, as the business knew it at a point in time vs now (run against the snapshot)
with versions as (
    select
        orders_snapshot.order_id,
        orders_snapshot.ordered_at,
        orders_snapshot.order_status,
        orders_snapshot.amount_gbp,
        orders_snapshot.dbt_valid_from,
        orders_snapshot.dbt_valid_to
    from {{ ref('orders_snapshot') }} as orders_snapshot
    where orders_snapshot.ordered_at >= '2026-10-01'
      and orders_snapshot.ordered_at < '2026-11-01'
),

as_known_on_1_nov as (
    select sum(versions.amount_gbp) as completed_revenue_gbp
    from versions
    where versions.order_status = 'completed'
      and versions.dbt_valid_from <= '2026-11-01 23:59:59'
      and (versions.dbt_valid_to > '2026-11-01 23:59:59' or versions.dbt_valid_to is null)
),

as_known_now as (
    select sum(versions.amount_gbp) as completed_revenue_gbp
    from versions
    where versions.order_status = 'completed'
      and versions.dbt_valid_to is null
)

select
    as_known_on_1_nov.completed_revenue_gbp as as_known_on_1_nov_gbp,
    as_known_now.completed_revenue_gbp as as_known_now_gbp,
    as_known_on_1_nov.completed_revenue_gbp - as_known_now.completed_revenue_gbp as changed_since_gbp
from as_known_on_1_nov
cross join as_known_now
