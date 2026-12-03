-- Fails (returns a row) if all-time net revenue in the event-dated mart differs from the value of
-- orders whose current version is 'completed' and whose first captured version was 'completed',
-- or if either total is missing.
with versions as (
    select
        orders_snapshot.order_id,
        orders_snapshot.order_status,
        orders_snapshot.amount_gbp,
        orders_snapshot.dbt_valid_to,
        row_number() over (
            partition by orders_snapshot.order_id
            order by orders_snapshot.dbt_valid_from
        ) as version_number
    from {{ ref('orders_snapshot') }} as orders_snapshot
),

first_seen_completed as (
    select versions.order_id
    from versions
    where versions.version_number = 1
      and versions.order_status = 'completed'
),

current_total as (
    select sum(versions.amount_gbp) as total_gbp
    from versions
    inner join first_seen_completed
        on first_seen_completed.order_id = versions.order_id
    where versions.dbt_valid_to is null
      and versions.order_status = 'completed'
),

mart_total as (
    select sum(fct_daily_revenue_events.net_revenue_gbp) as total_gbp
    from {{ ref('fct_daily_revenue_events') }} as fct_daily_revenue_events
)

select
    current_total.total_gbp as current_total_gbp,
    mart_total.total_gbp as mart_total_gbp
from current_total
cross join mart_total
where current_total.total_gbp is null
   or mart_total.total_gbp is null
   or current_total.total_gbp <> mart_total.total_gbp
