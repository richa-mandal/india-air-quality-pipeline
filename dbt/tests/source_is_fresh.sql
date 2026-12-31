-- Warn, but do not stop, when the newest reading is more than 60 days old.
{{ config(severity='warn') }}
select max(reading_date) as newest
from {{ ref('fct_aqi_hourly') }}
having max(reading_date) < current_date - 60
