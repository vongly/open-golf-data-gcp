with stage as (
    select
        id,
        lat,
        lng,
        address as address_raw,
        parse_address(address) as address,
        city,
        state,
        case
            when lower(trim(string_split(trim(a.address), ',')[-1])) in (
                'usa', 'u.s.a.', 'us', 'u.s.', 'united states', 'united states of america', 
                'canada', 
                'mexico', 'méxico',
                'australia'
            )
            then trim(string_split(trim(a.address), ',')[-1])
            else 'USA'
        end as country,
        phone as phone_raw,
        parse_phone(phone) as phone,
        website,
        replace(facilities__email, '%20', '') as email,
        _dlt_processed as updated,
        _dlt_id,
    from
        {{ source('course_details_raw', 'course_details') }} a
    qualify
        row_number() over(partition by id order by _dlt_processed desc) = 1
),

facilities_emails as (
    select
        _dlt_parent_id,
        list(value order by _dlt_list_idx) as emails
    from
        {{ source('course_details_raw', 'facilities_emails') }}
    group by
        _dlt_parent_id
),

base as (
    select
        a.id,
        a.lat,
        a.lng,
        a.address_raw,
        {% for component in ['street_number', 'street_name', 'street_type', 'unit', 'city', 'state', 'zip'] %}
            coalesce(
                a.address.{{ component }},
                {% if component in ['city', 'state'] %}
                    a.{{ component }},
                {% endif %}
                list_extract(
                    list_filter(
                        list_transform(sc.addresses, lambda address: address.{{ component }}),
                        lambda value: value is not null
                    ),
                    1
                )
            ) as {{ component }},
        {% endfor %}
        a.country,
        a.phone_raw,
        coalesce(
            a.phone.phones[1],
            list_filter(sc.phones, lambda p: len(p.phones) > 0)[1].phones[1]
        ) as phone,
        flatten(list_transform(sc.phones, lambda p: p.phones)) as phone_other,
        coalesce(a.email, sc.emails[1]) as email,
        list_distinct(
            list_concat(
                coalesce(fe.emails, []),
                coalesce(sc.emails, [])
            )
        ) as emails_other,
        a.website,
        a.updated
    from
        stage a

    left join
        facilities_emails fe
    on
        a._dlt_id = fe._dlt_parent_id

    left join
        {{ ref('scrapers_contacts') }} sc
    on
        a.id = sc.id

    where
        a.country = 'USA'
)

    select
        id,
        coalesce(mu.lat, b.lat) as lat,
        coalesce(mu.lng, b.lng) as lng,
        coalesce(mu.address_raw, b.address_raw) as address_raw,
        coalesce(mu.street_number, b.street_number) as street_number,
        coalesce(mu.street_name, b.street_name) as street_name,
        coalesce(mu.street_type, b.street_type) as street_type,
        coalesce(mu.unit, b.unit) as unit,
        coalesce(mu.city, b.city) as city,
        coalesce(mu.state, b.state) as state,
        coalesce(mu.zip, b.zip) as zip,
        coalesce(mu.country, b.country) as country,
        coalesce(mu.phone_raw, b.phone_raw) as phone_raw,
        coalesce(mu.phone, b.phone) as phone,
        b.phone_other,
        coalesce(mu.email, b.email) as email,
        b.emails_other,
        coalesce(mu.website, b.website) as website,
        b.updated
    from
        base b

    left join
        {{ ref('manual_updates_contacts') }} mu
    on
        b.id = mu.course_id