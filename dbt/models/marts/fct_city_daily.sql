-- One row per city and day: the city's official AQI at 4 pm.
--
-- From 2026 on it comes from CPCB's bulletin. For earlier days it is worked out the
-- way CPCB does it: the average of the city's stations at 4 pm. The table
-- mart_source_check shows that both ways give the same number.

with from_stations as (

    select
        s.city,
        f.reading_date,
        round(avg(f.aqi))::integer as aqi,
        count(*) as stations_reporting
    from {{ ref('fct_aqi_hourly') }} as f
    join {{ ref('dim_station') }} as s using (station_id)
    where hour(f.reading_at) = 16 and f.quality = 'ok'
    group by s.city, f.reading_date

),

combined as (

    select
        city,
        reading_date,
        coalesce(b.aqi, f.aqi) as aqi,
        b.pollutants,
        coalesce(b.stations_reporting, f.stations_reporting) as stations_reporting,
        b.stations_total,
        case when b.aqi is null then 'stations' else 'bulletin' end as source
    from {{ ref('stg_city_bulletin') }} as b
    full join from_stations as f using (city, reading_date)

)

select combined.*, categories.category
from combined
left join {{ ref('aqi_categories') }} as categories
    on combined.aqi between categories.min_aqi and categories.max_aqi
