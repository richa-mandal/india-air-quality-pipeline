-- One row per station. The agency that runs it is the text after the last " - ".

select
    "Station ID" as station_id,
    any_value("Station Name") as station_name,
    any_value(regexp_extract("Station Name", ' - ([^-]+)$', 1)) as agency,
    any_value("City") as city,
    any_value("State") as state
from {{ source('raw', 'aqi_wide') }}
group by "Station ID"
