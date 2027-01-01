select city, reading_date
from {{ ref('fct_city_daily') }}
group by city, reading_date
having count(*) > 1
