-- Every filled hour in the raw file must arrive in the fact table.
-- count("05:00:00") counts the filled cells in that column.
with raw_hours as (
    select
        {% for h in range(24) %}count("{{ '%02d' | format(h) }}:00:00"){{ ' + ' if not loop.last }}{% endfor %} as n
    from {{ source('raw', 'aqi_wide') }}
),
fact_hours as (
    select count(*) as n from {{ ref('fct_aqi_hourly') }}
)
select raw_hours.n as raw_n, fact_hours.n as fact_n
from raw_hours, fact_hours
where raw_hours.n <> fact_hours.n
