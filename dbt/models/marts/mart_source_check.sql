-- Do the two sources agree? One row per month: we work out each city's AQI from the
-- station readings at 4 pm and compare it with CPCB's bulletin of the same day.
-- CPCB keeps readings from frozen sensors, so this comparison keeps them too.

with from_stations as (

    select
        s.city,
        f.reading_date,
        avg(f.aqi) as aqi
    from {{ ref('fct_aqi_hourly') }} as f
    join {{ ref('dim_station') }} as s using (station_id)
    where hour(f.reading_at) = 16 and f.quality <> 'out_of_range'
    group by s.city, f.reading_date

)

select
    date_trunc('month', reading_date)::date as month,
    count(*) as city_days,
    count(*) filter (where abs(b.aqi - f.aqi) <= 1) as city_days_within_1,
    avg(abs(b.aqi - f.aqi)) as mean_difference
from {{ ref('stg_city_bulletin') }} as b
join from_stations as f using (city, reading_date)
group by all
