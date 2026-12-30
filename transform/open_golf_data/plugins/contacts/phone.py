import phonenumbers


def parse_phone(value, default_region="US"):
    """Return one country code and a list of valid national phone numbers."""

    if not value:
        return None, []

    country_code = None
    phones = set()

    for phone in value.split(","):
        phone = phone.strip()

        if not phone:
            continue

        try:
            parsed = phonenumbers.parse(phone, default_region)

            if not phonenumbers.is_valid_number(parsed):
                continue

            if country_code is None:
                country_code = parsed.country_code

            # All numbers are expected to belong to the same country.
            if parsed.country_code != country_code:
                continue

            national_number = phonenumbers.national_significant_number(parsed)
            phones.add(national_number)

        except phonenumbers.NumberParseException:
            continue

    return country_code, sorted(phones)
