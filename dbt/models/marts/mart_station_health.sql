-- One row per station: how reliable has it been over the last 90 days of data?

with last_day as (

    select max(reading_date) as day from {{ ref('fct_aqi_hourly') }}

),

recent as (

    select
        f.station_id,
        count(*) as hours_reported,
        count(*) filter (where f.quality = 'stuck') as stuck_hours,
        count(*) filter (where f.quality = 'ok') as good_hours
    from {{ ref('fct_aqi_hourly') }} as f, last_day
    where f.reading_date > last_day.day - 90
    group by f.station_id

)

select
    s.station_id,
    s.station_name,
    s.city,
    s.state,
    s.last_reading,
    coalesce(r.stuck_hours, 0) as stuck_hours_90d,
    round(100.0 * coalesce(r.good_hours, 0) / (90 * 24), 1) as good_pct_90d,
    case
        when r.station_id is null then 'silent'
        when r.stuck_hours > 0 then 'check sensor'
        when r.good_hours < 0.5 * 90 * 24 then 'patchy'
        else 'healthy'
    end as status
from {{ ref('dim_station') }} as s
left join recent as r using (station_id)
