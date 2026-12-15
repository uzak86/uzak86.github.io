-- October 2026 revenue read three ways, plus the 2 Nov row of the event-dated mart
with chapter_two_mart as (
    select sum(fct_daily_revenue.completed_revenue_gbp) as october_gbp
    from {{ ref('fct_daily_revenue') }} as fct_daily_revenue
    where fct_daily_revenue.order_date >= '2026-10-01'
      and fct_daily_revenue.order_date < '2026-11-01'
),

current_status as (
    select sum(status_applied.amount_gbp) as october_gbp
    from {{ ref('int_orders__status_applied') }} as status_applied
    where status_applied.order_status = 'completed'
      and status_applied.ordered_at >= '2026-10-01'
      and status_applied.ordered_at < '2026-11-01'
),

event_dated as (
    select sum(revenue_events.net_revenue_gbp) as october_gbp
    from {{ ref('fct_daily_revenue_events') }} as revenue_events
    where revenue_events.revenue_date >= '2026-10-01'
      and revenue_events.revenue_date < '2026-11-01'
),

second_of_november as (
    select
        revenue_events.sales_gbp,
        revenue_events.refunds_gbp,
        revenue_events.net_revenue_gbp
    from {{ ref('fct_daily_revenue_events') }} as revenue_events
    where revenue_events.revenue_date = '2026-11-02'
)

select
    chapter_two_mart.october_gbp as chapter_two_mart_october_gbp,
    current_status.october_gbp as current_status_october_gbp,
    event_dated.october_gbp as event_dated_october_gbp,
    second_of_november.sales_gbp as nov_2_sales_gbp,
    second_of_november.refunds_gbp as nov_2_refunds_gbp,
    second_of_november.net_revenue_gbp as nov_2_net_gbp
from chapter_two_mart
cross join current_status
cross join event_dated
left join second_of_november
    on true
