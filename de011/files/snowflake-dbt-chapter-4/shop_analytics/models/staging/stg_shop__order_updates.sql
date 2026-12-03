with source as (
    select distinct * from {{ source('shop', 'order_updates') }}
),

renamed as (
    select
        source.order_id,
        lower(trim(source.status)) as order_status,
        cast(source.updated_at as timestamp) as updated_at
    from source
)

select * from renamed
