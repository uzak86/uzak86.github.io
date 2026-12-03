-- one row per order with its CURRENT status: the latest status update if there is one,
-- otherwise the status the order was placed with; updated_at = when that status took effect
with orders as (
    select * from {{ ref('stg_shop__orders') }}
),

latest_updates as (
    select
        order_updates.order_id,
        order_updates.order_status,
        order_updates.updated_at
    from {{ ref('stg_shop__order_updates') }} as order_updates
    qualify row_number() over (partition by order_updates.order_id order by order_updates.updated_at desc) = 1
)

select
    orders.order_id,
    orders.customer_id,
    orders.ordered_at,
    coalesce(latest_updates.order_status, orders.order_status) as order_status,
    orders.amount_gbp,
    coalesce(latest_updates.updated_at, orders.ordered_at) as updated_at
from orders
left join latest_updates
    on latest_updates.order_id = orders.order_id
