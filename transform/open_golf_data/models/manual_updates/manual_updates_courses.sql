with stage as (
    select
        course_id,
        field_name,
        value
    from
        {{ source('manual_updates_raw', 'manual_updates') }}
    where
        approved = 1
        and table_name = 'courses'
    qualify
        row_number() over(partition by course_id, field_name order by created_at desc) = 1
)

    select
        course_id,
        max(case when field_name = 'course_name' then value end)::varchar as course_name,
        max(case when field_name = 'club_name' then value end)::varchar as club_name,
        max(case when field_name = 'par' then value end)::integer as par,
        max(case when field_name = 'holes' then value end)::integer as holes,
        max(case when field_name = 'yardage' then value end)::integer as yardage,
        max(case when field_name = 'architect' then value end)::varchar as architect,
        max(case when field_name = 'year_built' then value end)::integer as year_built,
        max(case when field_name = 'description' then value end)::varchar as description,
    from
        stage
    group by
        course_id
