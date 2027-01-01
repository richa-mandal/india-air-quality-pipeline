-- One row per city and day from CPCB's official bulletin: the average of the past
-- 24 hours, at 4 pm.

select
    city,
    date as reading_date,
    aqi,
    category,
    pollutants,
    stations_reporting,
    stations_total
from {{ source('raw', 'city_bulletin') }}
