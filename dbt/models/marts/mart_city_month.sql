-- One row per city and month: the table behind the charts.
-- Stations are averaged within each day first, so a city's busiest station does not dominate.

with city_day as (

    select
        s.city,
        s.state,
        d.reading_date,
        avg(d.aqi_mean) as aqi,
        count(*) as stations
    from {{ ref('fct_station_daily') }} as d
    join {{ ref('dim_station') }} as s using (station_id)
    group by all

)

select
    city,
    state,
    date_trunc('month', reading_date)::date as month,
    avg(aqi) as aqi_mean,
    count(*) as days_reported,
    count(*) filter (where aqi > 200) as poor_days,
    avg(stations) as stations
from city_day
group by all
