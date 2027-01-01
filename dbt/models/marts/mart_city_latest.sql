-- One row per city in the newest bulletin, compared with the days and the year before.

with newest as (

    select max(reading_date) as day
    from {{ ref('fct_city_daily') }}
    where source = 'bulletin'

),

recent as (

    select
        city,
        max(aqi) filter (where reading_date = day - 1) as aqi_day_before,
        avg(aqi) filter (where reading_date > day - 7) as week_mean,
        avg(aqi) filter (
            where reading_date > day - interval 1 year - interval 7 day
              and reading_date <= day - interval 1 year
        ) as week_mean_last_year
    from {{ ref('fct_city_daily') }}, newest
    where reading_date <= day
    group by city

)

select
    today.city,
    place.state,
    place.latitude,
    place.longitude,
    today.reading_date,
    today.aqi,
    today.category,
    today.pollutants,
    today.stations_reporting,
    today.stations_total,
    today.aqi - recent.aqi_day_before as change,
    recent.week_mean,
    recent.week_mean_last_year
from {{ ref('fct_city_daily') }} as today
join newest on today.reading_date = newest.day
join recent using (city)
left join {{ ref('dim_city') }} as place using (city)
where today.source = 'bulletin'
