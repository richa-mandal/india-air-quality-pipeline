-- Turn 24 hour columns into 24 rows, and give the columns clean names.
-- UNPIVOT drops empty hours by itself.

with long as (

    unpivot {{ source('raw', 'aqi_wide') }}
    on columns('^\d\d:00:00$')
    into name hour_label value aqi

)

select
    "Station ID" as station_id,
    cast("Date" as timestamp) + cast(left(hour_label, 2) as integer) * interval 1 hour as reading_at,
    cast("Date" as date) as reading_date,
    aqi
from long
