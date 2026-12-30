from collections.abc import Sequence
import inspect

import dlt
from dlt.sources import incremental

import re

class APIResource:
    def __init__(
        self,
        object: str | Sequence[str],
        call: object,
        write_disposition: str = "append",
        incremental_attribute: str | None = None,
        incremental_initial_value: int = 0,
        api_source: str | None = None,
        table_name: str | None = None,
        **kwargs,
    ):

        """
            incremental_details expects a dictionary with keys:
                - attribute: The attribute used for incremental loading
                - initial_value: The initial value for the incremental attribute
        
            i.e.
            incremental_details = {
                "attribute": "created",
                "initial_value": 0,
            }
        """

        self.call = call
        self.object = object
        if table_name is None:
            if isinstance(self.object, str):
                self.table_name = self.object
            else:
                raise ValueError("table_name is required when object is not a string")
        else:
            self.table_name = table_name
        self.api_source = api_source
        self.write_disposition = write_disposition

        self.incremental_attribute = incremental_attribute
        self.incremental_obj = (
            incremental(incremental_attribute, initial_value=incremental_initial_value)
            if incremental_attribute else None
        )

        # Expected kwargs
        self.table_name_prefix = kwargs.get("table_name_prefix", "")
        self.table_name_suffix = kwargs.get("table_name_suffix", "")
        self.primary_key = kwargs.get("primary_key")

    def yield_query_results(self, incremental_obj: incremental | None = None):
        # Incremental Filter -> requires incremental attribute
        if self.incremental_attribute:
            if incremental_obj:
                if incremental_obj.last_value:
                    incremental_value = incremental_obj.last_value
                else:
                    incremental_value = None
            else:
                incremental_value = None
        else:
            incremental_value = None

        args = {
            "object": self.object,
            "incremental": {
                "attribute": self.incremental_attribute,
                "value": incremental_value,
            }
        }

        yield from self.call.yield_records(**args)

    async def yield_query_results_async(self, incremental_obj: incremental | None = None):
        if self.incremental_attribute:
            incremental_value = incremental_obj.last_value if incremental_obj else None
        else:
            incremental_value = None

        args = {
            "object": self.object,
            "incremental": {
                "attribute": self.incremental_attribute,
                "value": incremental_value,
            },
        }

        async for record in self.call.yield_records(**args):
            yield record

    def create_resource(self):
        resource_name = self.table_name

        if resource_name is None:
            if not isinstance(self.object, str):
                raise ValueError("table_name is required when object is not a string")
            resource_name = self.object

        table_name = (
            f"{self.table_name_prefix}{resource_name}{self.table_name_suffix}"
        )

        # Identifies async vs sync calls
        if inspect.isasyncgenfunction(self.call.yield_records):
            @dlt.resource(
                name=table_name,
                table_name=table_name,
                write_disposition=self.write_disposition,
                primary_key=self.primary_key,
            )
            async def my_resource(incremental_obj=self.incremental_obj):
                # primary_key=None -> to record history of slow changing fields
                async for record in self.yield_query_results_async(
                    incremental_obj=incremental_obj
                ):
                    yield record
        else:
            @dlt.resource(
                name=table_name,
                table_name=table_name,
                write_disposition=self.write_disposition,
                primary_key=self.primary_key,
            )
            def my_resource(incremental_obj=self.incremental_obj):
                yield from self.yield_query_results(incremental_obj=incremental_obj)
        return my_resource()
