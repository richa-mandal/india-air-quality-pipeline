-- Warn, but do not stop, when the newest bulletin is more than 3 days old.
{{ config(severity='warn') }}
select max(reading_date) as newest
from {{ ref('stg_city_bulletin') }}
having max(reading_date) < current_date - 3
