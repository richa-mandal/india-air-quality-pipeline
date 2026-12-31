-- One row per station and hour, with a quality flag. Bad readings are flagged, never deleted.
--
-- Frozen sensors: when a value differs from the one before, a new "run" starts.
-- Counting the starts so far gives every run its own number, and a run of
-- {{ var('stuck_hours') }}+ identical hours is flagged as stuck.

with marked as (

    select
        *,
        aqi is distinct from lag(aqi) over station_time
        or reading_at - lag(reading_at) over station_time > interval 1 hour as starts_run
    from {{ ref('stg_aqi_hourly') }}
    window station_time as (partition by station_id order by reading_at)

),

runs as (

    select
        *,
        sum(starts_run::int) over (
            partition by station_id order by reading_at rows unbounded preceding
        ) as run_number
    from marked

),

sized as (

    select *, count(*) over (partition by station_id, run_number) as run_hours
    from runs

)

select
    station_id,
    reading_at,
    reading_date,
    aqi,
    case
        when aqi < 0 or aqi > 500 then 'out_of_range'
        when run_hours >= {{ var('stuck_hours') }} then 'stuck'
        else 'ok'
    end as quality
from sized
