-- Warn, but do not stop, when the station file is more than 200 days old.
-- Its author updates it about twice a year; the daily bulletin fills the time between.
{{ config(severity='warn') }}
select max(reading_date) as newest
from {{ ref('fct_aqi_hourly') }}
having max(reading_date) < current_date - 200
