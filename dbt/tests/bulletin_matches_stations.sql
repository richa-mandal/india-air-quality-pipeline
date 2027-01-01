-- Two independent sources must tell the same story: in every month that both cover,
-- at least 95% of city-days must agree within 1 AQI point.
select *
from {{ ref('mart_source_check') }}
where city_days_within_1 < 0.95 * city_days
