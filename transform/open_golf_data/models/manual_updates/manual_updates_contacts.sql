with stage as (
    select
        course_id,
        field_name,
        value
    from
        {{ source('manual_updates_raw', 'manual_updates') }}
    where
        approved = 1
        and table_name = 'contacts'
    qualify
        row_number() over(partition by course_id, field_name order by created_at desc) = 1
)

    /* phone_other and emails_other are not yet supported for manual updates */
    select
        course_id,
        max(case when field_name = 'lat' then value end)::decimal as lat,
        max(case when field_name = 'lng' then value end)::decimal as lng,
        max(case when field_name = 'address_raw' then value end)::varchar as address_raw,
        max(case when field_name = 'street_number' then value end)::varchar as street_number,
        max(case when field_name = 'street_name' then value end)::varchar as street_name,
        max(case when field_name = 'street_type' then value end)::varchar as street_type,
        max(case when field_name = 'unit' then value end)::varchar as unit,
        max(case when field_name = 'city' then value end)::varchar as city,
        max(case when field_name = 'state' then value end)::varchar as state,
        max(case when field_name = 'zip' then value end)::varchar as zip,
        max(case when field_name = 'country' then value end)::varchar as country,
        max(case when field_name = 'phone_raw' then value end)::varchar as phone_raw,
        max(case when field_name = 'phone' then value end)::varchar as phone,
        /*max(case when field_name = 'phone_other' then value end)::varchar as phone_other,*/
        max(case when field_name = 'email' then value end)::varchar as email,
        /*max(case when field_name = 'emails_other' then value end)::varchar as emails_other,*/
        max(case when field_name = 'website' then value end)::varchar as website,
    from
        stage
    group by
        course_id
