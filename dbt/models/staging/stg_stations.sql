-- One row per station. The agency that runs it is the text after the last " - ".
-- station_fixes.csv corrects the few stations that the source files under the wrong place.

with stations as (

    select
        "Station ID" as station_id,
        trim(any_value("Station Name")) as station_name,
        trim(any_value("City")) as city,
        any_value("State") as state
    from {{ source('raw', 'aqi_wide') }}
    group by "Station ID"

)

select
    s.station_id,
    s.station_name,
    regexp_extract(s.station_name, ' - ([^-]+)$', 1) as agency,
    coalesce(f.city, s.city) as city,
    coalesce(f.state, s.state) as state
from stations as s
left join {{ ref('station_fixes') }} as f using (station_id)
