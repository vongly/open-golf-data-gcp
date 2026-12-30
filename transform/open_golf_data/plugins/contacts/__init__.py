import duckdb

from dbt.adapters.duckdb.plugins import BasePlugin

from .address import parse_address
from .phone import parse_phone


class Plugin(BasePlugin):

    def configure_connection(self, conn):
        conn.create_function(
            "parse_address",
            parse_address,
            parameters=[duckdb.sqltypes.VARCHAR],
            return_type=duckdb.struct_type({
                "street_number": duckdb.sqltypes.VARCHAR,
                "street_name": duckdb.sqltypes.VARCHAR,
                "street_type": duckdb.sqltypes.VARCHAR,
                "unit": duckdb.sqltypes.VARCHAR,
                "city": duckdb.sqltypes.VARCHAR,
                "state": duckdb.sqltypes.VARCHAR,
                "zip": duckdb.sqltypes.VARCHAR,
            }),
            null_handling="special",
        )

        conn.create_function(
            "parse_phone",
            self.parse_phone_result,
            parameters=[duckdb.sqltypes.VARCHAR],
            return_type=duckdb.struct_type({
                "country_code": duckdb.sqltypes.INTEGER,
                "phones": duckdb.list_type(duckdb.sqltypes.VARCHAR),
            }),
            null_handling="special",
        )

    @staticmethod
    def parse_phone_result(value):
        country_code, phones = parse_phone(value)
        return {"country_code": country_code, "phones": phones}
