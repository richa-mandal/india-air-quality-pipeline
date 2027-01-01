-- One row per city: its state, and where to draw it on the map.

with names as (

    select city from {{ ref('dim_station') }}
    union
    select city from {{ ref('stg_city_bulletin') }}

),

states as (

    select city, any_value(state) as state, count(*) as stations
    from {{ ref('dim_station') }}
    group by city

)

select
    city,
    states.state,
    coalesce(states.stations, 0) as stations,
    place.latitude,
    place.longitude
from names
left join states using (city)
left join {{ ref('city_locations') }} as place using (city)
