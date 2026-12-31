-- A test passes when it returns no rows. Here: no station has two readings for one hour.
select station_id, reading_at
from {{ ref('fct_aqi_hourly') }}
group by station_id, reading_at
having count(*) > 1
