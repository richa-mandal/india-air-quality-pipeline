-- Is the air getting better, or did we just add stations in cleaner towns?
-- Compares the average of all stations with the average of the same stations every year.
-- Only January to November is used, because the data of 2026 ends there. A new year
-- joins the comparison when its November is complete.

with newest_year as (

    select max(year(reading_date)) as year
    from {{ ref('fct_station_daily') }}
    where month(reading_date) = 11 and day(reading_date) = 30

),

station_year as (

    select
        station_id,
        year(reading_date) as year,
        avg(aqi_mean) as aqi,
        count(*) as valid_days
    from {{ ref('fct_station_daily') }}
    where month(reading_date) <= 11
      and year(reading_date) between 2019 and (select year from newest_year)
    group by all

),

steady as (

    -- stations with at least 200 valid days in every single year
    select station_id
    from station_year
    where valid_days >= 200
    group by station_id
    having count(*) = (select count(distinct year) from station_year)

)

select
    year,
    avg(aqi) as aqi_all_stations,
    count(*) as all_stations,
    avg(aqi) filter (where station_id in (select station_id from steady)) as aqi_same_stations,
    count(*) filter (where station_id in (select station_id from steady)) as same_stations
from station_year
group by year
