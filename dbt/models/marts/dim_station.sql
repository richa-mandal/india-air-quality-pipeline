-- One row per station, with the period it has been reporting.

select
    s.station_id,
    s.station_name,
    s.agency,
    s.city,
    s.state,
    min(f.reading_date) as first_reading,
    max(f.reading_date) as last_reading
from {{ ref('stg_stations') }} as s
left join {{ ref('fct_aqi_hourly') }} as f using (station_id)
group by all
