-- One row per station and day. A day counts only with {{ var('min_hours_per_day') }}+ good hours.

with daily as (

    select
        station_id,
        reading_date,
        count(*) as good_hours,
        avg(aqi) as aqi_mean,
        max(aqi) as aqi_max
    from {{ ref('fct_aqi_hourly') }}
    where quality = 'ok'
    group by station_id, reading_date

)

select
    daily.*,
    categories.category
from daily
left join {{ ref('aqi_categories') }} as categories
    on round(daily.aqi_mean) between categories.min_aqi and categories.max_aqi
where good_hours >= {{ var('min_hours_per_day') }}
