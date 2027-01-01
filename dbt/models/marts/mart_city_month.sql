-- One row per city and month: the table behind the charts.

select
    d.city,
    c.state,
    date_trunc('month', d.reading_date)::date as month,
    avg(d.aqi) as aqi_mean,
    count(*) as days_reported,
    count(*) filter (where d.aqi > 200) as poor_days,
    avg(d.stations_reporting) as stations
from {{ ref('fct_city_daily') }} as d
left join {{ ref('dim_city') }} as c using (city)
group by all
