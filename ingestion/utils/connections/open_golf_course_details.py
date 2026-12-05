from datetime import datetime, timezone
import json
import hashlib

import asyncio
import httpx
import dlt

from config import OPEN_GOLF_KEY

BASE_URL = "https://api.opengolfapi.org/api/v1/courses"


class OpenGolfCourseDetailsCall():
    def __init__(
        self,
        api_key: str = OPEN_GOLF_KEY,
        url: str = BASE_URL,
        test: bool = False,
        test_limit: int = 1,
        existing_primary_keys: set | None = None
    ):
    
        self.url = url
        self.headers = {"Authorization": f"Bearer {api_key}"}

        self.test = test
        if self.test:
            if not test_limit or test_limit < 1:
                self.test_limit = 1
            else:
                self.test_limit = test_limit

        self.existing_primary_keys = existing_primary_keys

    async def yield_records(
        self,
        object: list[str],
        incremental: dict | None = None,
        processed_timestamp: datetime = datetime.now(timezone.utc),
    ):

        async with httpx.AsyncClient(timeout=10) as client:
            batch_size = 1

            async def fetch_record(course_id: str):
                endpoint = f"{self.url}/{course_id}"
                params = {"limit": 1}

                response = await client.get(
                    endpoint,
                    headers=self.headers,
                    params=params,
                )
                response.raise_for_status()
                record = response.json()
                
                if record:
                    # Builds a hash to detect changes - use as primary key for ingestion
                    _dlt_unique_key_hash = hashlib.sha256(
                        json.dumps(record, sort_keys=True, separators=(",", ":")).encode("utf-8")
                    ).hexdigest()

                    if self.existing_primary_keys and not self.test:
                        if str(_dlt_unique_key_hash) in self.existing_primary_keys:
                            return None
                        self.existing_primary_keys.add(_dlt_unique_key_hash)

                    record["_dlt_unique_key_hash"] = _dlt_unique_key_hash
                    record["_dlt_processed"] = processed_timestamp
                    
                    return record
                
                return None

            # Process async calls as they finish
            for start in range(0, len(object), batch_size):
                batch = object[start : start + batch_size]
                records = await asyncio.gather(
                    *(fetch_record(course_id) for course_id in batch)
                )

                for record in records:
                    if record:
                        yield record


