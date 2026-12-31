select *
from {{ ref('fct_aqi_hourly') }}
where reading_at > now()::timestamp + interval 1 day
