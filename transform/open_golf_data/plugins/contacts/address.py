import usaddress


def parse_address(value):
    if not value:
        return None

    try:
        parsed, address_type = usaddress.tag(value)

        return {
            "street_number": parsed.get("AddressNumber"),
            "street_name": parsed.get("StreetName"),
            "street_type": parsed.get("StreetNamePostType"),
            "unit": " ".join(filter(None, [
                parsed.get("OccupancyType"),
                parsed.get("OccupancyIdentifier")
            ])) or None,
            "city": parsed.get("PlaceName"),
            "state": parsed.get("StateName"),
            "zip": parsed.get("ZipCode")
        }

    except usaddress.RepeatedLabelError:
        return None
