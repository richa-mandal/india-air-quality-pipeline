-- The bulletin prints a number and a category. If they don't fit, we misread the PDF.
select b.*
from {{ source('raw', 'city_bulletin') }} as b
left join {{ ref('aqi_categories') }} as c
    on b.aqi between c.min_aqi and c.max_aqi
where b.category is distinct from c.category
