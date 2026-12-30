with base as (
    select
        id,
        course_name,
        club_name,
        par,
        holes,
        yardage,
        architect,
        year_built,
        facilities___web__description as description,
        _dlt_processed as updated,
    from
        {{ source('course_details_raw', 'course_details') }}
    qualify
        row_number() over(partition by id order by _dlt_processed desc) = 1
)

    select
        id,
        coalesce(mu.course_name, b.course_name) as course_name,
        coalesce(mu.club_name, b.club_name) as club_name,
        coalesce(mu.par, b.par) as par,
        coalesce(mu.holes, b.holes) as holes,
        coalesce(mu.yardage, b.yardage) as yardage,
        coalesce(mu.architect, b.architect) as architect,
        coalesce(mu.year_built, b.year_built) as year_built,
        coalesce(mu.description, b.description) as description,
        b.updated
    from
        base b

    left join
        {{ ref('manual_updates_courses') }} mu
    on
        b.id = mu.course_id
