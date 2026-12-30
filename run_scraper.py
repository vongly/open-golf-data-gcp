
if __name__ == "__main__":
    from scrapy.crawler import CrawlerProcess
    from ingest.utils.scrapers.scrape_golf_course import GolfCourseContactSpider
    from ingest.utils.helpers import query_gcs


    result = query_gcs(
        query="""
            select
                id,
                website
            from 
                read_parquet('gs://where-the-golf-data/prod/courses/contacts/*.parquet')
        """
    )

    if result is None:
        raise RuntimeError("Failed to query course contacts from GCS")
    courses = list(
        dict.fromkeys(
            (row["id"], row["website"])
            for row in result.to_pylist()
            if row["website"] is not None and row["website"] != ""
        )
    )

    output_file = "contacts.csv"
    # Respect robots.txt, limit request speed, and overwrite the CSV output.
    process = CrawlerProcess(
        settings={
            "ROBOTSTXT_OBEY": True,
            "USER_AGENT": "OpenGolfDataContactBot/1.0",
            "DOWNLOAD_DELAY": 0.5,
            "DOWNLOAD_TIMEOUT": 30,
            "CONCURRENT_REQUESTS": 32,
            "CONCURRENT_REQUESTS_PER_DOMAIN": 4,
            "DOWNLOAD_HANDLERS": {
                "http": "scrapy_playwright.handler.ScrapyPlaywrightDownloadHandler",
                "https": "scrapy_playwright.handler.ScrapyPlaywrightDownloadHandler",
            },
            "TWISTED_REACTOR": "twisted.internet.asyncioreactor.AsyncioSelectorReactor",
            "PLAYWRIGHT_MAX_PAGES_PER_CONTEXT": 4,
            "PLAYWRIGHT_DEFAULT_NAVIGATION_TIMEOUT": 20000,
            "LOG_LEVEL": "WARNING",
            "FEEDS": {
                output_file: {
                    "format": "csv",
                    "encoding": "utf-8",
                    "mode": "overwrite",
                    "item_export_kwargs": {"join_multivalued": ";"},
                    "fields": [
                        "id",
                         "website",
                         "redirect_url",
                         "emails",
                         "phones",
                         "addresses",
                        "errors",
                        "created_at",
                    ],
                }
            },
        }
    )
    # Start Scrapy and wait until the crawl completes.
    process.crawl(GolfCourseContactSpider, courses=courses)
    process.start()