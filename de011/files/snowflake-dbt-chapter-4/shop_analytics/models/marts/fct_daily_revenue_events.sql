-- one row per calendar day on which revenue moved: a sale counts on the day the order was placed,
-- a refund counts (as a negative) on the date of its recorded status change (dbt_valid_from, which the
-- timestamp snapshot takes from the source's updated_at). No period lock: a change captured later but
-- dated in an earlier period lands in that earlier period.
with versions as (
    select
        orders_snapshot.order_id,
        orders_snapshot.ordered_at,
        orders_snapshot.order_status,
        orders_snapshot.amount_gbp,
        orders_snapshot.dbt_valid_from,
        lag(orders_snapshot.order_status) over (
            partition by orders_snapshot.order_id
            order by orders_snapshot.dbt_valid_from
        ) as previous_status
    from {{ ref('orders_snapshot') }} as orders_snapshot
),

sales as (
    select
        cast(versions.ordered_at as date) as revenue_date,
        versions.amount_gbp as sales_gbp,
        cast(0 as numeric(10, 2)) as refunds_gbp
    from versions
    where versions.previous_status is null
      and versions.order_status = 'completed'
),

refunds as (
    select
        cast(versions.dbt_valid_from as date) as revenue_date,
        cast(0 as numeric(10, 2)) as sales_gbp,
        versions.amount_gbp as refunds_gbp
    from versions
    where versions.previous_status = 'completed'
      and versions.order_status = 'refunded'
),

events as (
    select * from sales
    union all
    select * from refunds
)

select
    events.revenue_date,
    sum(events.sales_gbp) as sales_gbp,
    sum(events.refunds_gbp) as refunds_gbp,
    sum(events.sales_gbp) - sum(events.refunds_gbp) as net_revenue_gbp
from events
group by events.revenue_date
