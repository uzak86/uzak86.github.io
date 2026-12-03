{{ config(materialized='incremental', unique_key='order_id') }}

with orders as (
    select * from {{ ref('stg_shop__orders') }}
)

select
    orders.order_id,
    orders.customer_id,
    orders.ordered_at,
    orders.order_status,
    orders.amount_gbp
from orders
{% if is_incremental() %}
-- window on event time: read staged orders placed on or after the latest ordered_at
-- already in this table minus 3 days (when an order was placed, not when it arrived);
-- unique_key is the match key: matching rows are updated, new keys are inserted
-- (staging supplies one row per order_id)
where orders.ordered_at >= (
    select {{ dbt.dateadd('day', -3, 'max(existing.ordered_at)') }}
    from {{ this }} as existing
)
{% endif %}
