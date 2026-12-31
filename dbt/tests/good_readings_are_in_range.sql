select *
from {{ ref('fct_aqi_hourly') }}
where quality = 'ok' and aqi not between 0 and 500
