select
    id,
    course_name,
    club_name,
    city,
    state,
    address,
    lat,
    lng,
    type,
    par,
    holes,
    yardage,
    architect,
    year_built,
    description,
    phone,
    website,
    address,
    postal_code,
    facilities___web__description as description,
    facilities__email as email,
--    _dlt_id,
--    _dlt_load_id,
    _dlt_processed as updated,
from
    {{ source('course_details_raw', 'course_details') }}
qualify
    row_number() over(partition by id order by _dlt_processed desc) = 1
