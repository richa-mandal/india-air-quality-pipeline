-- One row per city and day from CPCB's official bulletin: the average of the past
-- 24 hours, at 4 pm.
--
-- Since November 2026 the bulletin lists Kalyan twice: one row for two of its stations
-- and one for the third. Rows of the same city are combined, weighted by their stations.

select
    city,
    date as reading_date,
    round(sum(aqi * stations_reporting) / sum(stations_reporting))::integer as aqi,
    arg_max(pollutants, stations_reporting) as pollutants,
    sum(stations_reporting)::integer as stations_reporting,
    max(stations_total) as stations_total
from {{ source('raw', 'city_bulletin') }}
group by city, date
