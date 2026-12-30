with stage as (
    select 
        id,
        website,
        redirect_url,
        string_split(replace(trim(emails), '%20', ''), ';') as emails,
        string_split(trim(phones), ';') as phones,
        string_split(trim(addresses), ';') as addresses,
        created_at
    from 
        {{ source('enrichments_raw', 'scrapers_contacts') }}
    group by all
)

select
    id,
    website,
    redirect_url,
    emails,
    list_transform(phones, lambda x: parse_phone(x)) as phones,
    list_transform(addresses, lambda x: parse_address(x)) as addresses,
    created_at
from
    stage
qualify
    row_number() over (partition by id order by created_at desc) = 1
