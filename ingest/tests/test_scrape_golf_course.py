import asyncio
import csv
import io
import json
import runpy
import subprocess
import sys
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from types import SimpleNamespace

import pyarrow as pa
import pytest
from playwright.sync_api import sync_playwright
from scrapy.exceptions import CannotResolveHostError, IgnoreRequest
from scrapy.exporters import CsvItemExporter
from scrapy.http import HtmlResponse
from scrapy.spidermiddlewares.httperror import HttpError
from twisted.python.failure import Failure

from ingest.utils.scrapers.scrape_golf_course import GolfCourseContactSpider


def test_shared_website_exports_each_course_with_timestamp():
    spider = GolfCourseContactSpider(
        courses=[("course-1", "example.com"), ("course-2", "example.com")]
    )

    async def initial_requests():
        return [request async for request in spider.start()]

    requests = asyncio.run(initial_requests())
    items = []
    for request in requests:
        response = HtmlResponse(
            url=request.url,
            body=b"<html><body>info@example.com</body></html>",
            request=request,
        )
        items.extend(spider.parse_home(response, **request.cb_kwargs))

    output = io.BytesIO()
    exporter = CsvItemExporter(output)
    exporter.start_exporting()
    for item in items:
        exporter.export_item(item)
    exporter.finish_exporting()
    rows = list(csv.DictReader(io.StringIO(output.getvalue().decode())))

    assert [row["id"] for row in rows] == ["course-1", "course-2"]
    assert all(row["website"] == "example.com" for row in rows)
    assert all(
        datetime.fromisoformat(row["created_at"]).utcoffset() == timezone.utc.utcoffset(None)
        for row in rows
    )


def test_failed_request_keeps_course_id_and_timestamp():
    spider = GolfCourseContactSpider(courses=[("course-1", "example.com")])

    async def initial_request():
        return [request async for request in spider.start()][0]

    request = asyncio.run(initial_request())
    failure = SimpleNamespace(
        request=request, getErrorMessage=lambda: "failed", check=lambda *args: False
    )
    [retry] = spider.request_failed(failure)
    assert retry.meta["playwright"] is True
    assert retry.cb_kwargs["state"] is request.cb_kwargs["state"]
    failure.request = retry
    [item] = spider.request_failed(failure)

    assert item["id"] == "course-1"
    assert datetime.fromisoformat(item["created_at"]).utcoffset() == timezone.utc.utcoffset(None)
    assert item["errors"] == [f"{request.url}: failed"] * 2


def test_empty_site_uses_browser_after_all_contact_pages_finish():
    spider = GolfCourseContactSpider(courses=[("course-1", "example.com")])

    async def initial_request():
        return [request async for request in spider.start()][0]

    home = asyncio.run(initial_request())
    response = HtmlResponse(
        url=home.url, body=b'<a href="/contact">Contact</a>', request=home
    )
    [contact] = list(spider.parse_home(response, **home.cb_kwargs))
    response = HtmlResponse(url=contact.url, body=b"<html></html>", request=contact)
    [browser_home] = list(spider.parse_contact(response, **contact.cb_kwargs))
    assert browser_home.meta["playwright"] is True

    response = HtmlResponse(
        url=browser_home.url,
        body=b'<a href="/contact">Contact</a>',
        request=browser_home,
    )
    [browser_contact] = list(spider.parse_home(response, **browser_home.cb_kwargs))
    assert browser_contact.meta["playwright"] is True
    response = HtmlResponse(
        url=browser_contact.url,
        body=b"<body>help@example.com</body>",
        request=browser_contact,
    )
    [item] = list(spider.parse_contact(response, **browser_contact.cb_kwargs))
    assert item["id"] == "course-1"
    assert item["emails"] == ["help@example.com"]
    assert item["errors"] == []


def test_robots_denial_does_not_trigger_browser():
    spider = GolfCourseContactSpider(courses=[("course-1", "example.com")])

    async def initial_request():
        return [request async for request in spider.start()][0]

    request = asyncio.run(initial_request())
    failure = SimpleNamespace(
        request=request,
        getErrorMessage=lambda: "Forbidden by robots.txt",
        check=lambda *errors: IgnoreRequest in errors,
    )
    [item] = spider.request_failed(failure)
    assert item["id"] == "course-1"
    assert item["errors"] == [f"{request.url}: Forbidden by robots.txt"]


def test_dns_failure_does_not_retry_in_browser():
    spider = GolfCourseContactSpider(courses=[("course-1", "example.com")])

    async def initial_request():
        return [request async for request in spider.start()][0]

    request = asyncio.run(initial_request())
    failure = Failure(CannotResolveHostError("DNS lookup failed"))
    failure.request = request

    [item] = spider.request_failed(failure)
    assert item["id"] == "course-1"
    assert item["errors"] == [f"{request.url}: DNS lookup failed"]


def test_contact_dns_failure_does_not_trigger_browser_home():
    spider = GolfCourseContactSpider(courses=[("course-1", "example.com")])

    async def initial_request():
        return [request async for request in spider.start()][0]

    home = asyncio.run(initial_request())
    response = HtmlResponse(
        url=home.url, body=b'<a href="/contact">Contact</a>', request=home
    )
    [contact] = list(spider.parse_home(response, **home.cb_kwargs))
    failure = Failure(CannotResolveHostError("DNS lookup failed"))
    failure.request = contact

    [item] = spider.request_failed(failure)
    assert item["id"] == "course-1"
    assert item["errors"] == [f"{contact.url}: DNS lookup failed"]


def test_http_error_records_status_before_browser_retry():
    spider = GolfCourseContactSpider(courses=[("course-1", "example.com")])

    async def initial_request():
        return [request async for request in spider.start()][0]

    request = asyncio.run(initial_request())
    response = HtmlResponse(url=request.url, status=403, request=request)
    failure = Failure(HttpError(response, "Ignoring non-200 response"))
    failure.request = request

    [retry] = spider.request_failed(failure)
    assert retry.meta["playwright"] is True
    assert retry.cb_kwargs["state"].errors == [f"{request.url}: HTTP 403"]


def test_failed_contact_page_is_retried_even_if_home_has_contacts():
    spider = GolfCourseContactSpider(courses=[("course-1", "example.com")])

    async def initial_request():
        return [request async for request in spider.start()][0]

    home = asyncio.run(initial_request())
    response = HtmlResponse(
        url=home.url,
        body=b'<body>home@example.com <a href="/contact">Contact</a></body>',
        request=home,
    )
    [contact] = list(spider.parse_home(response, **home.cb_kwargs))
    failure = SimpleNamespace(
        request=contact, getErrorMessage=lambda: "failed", check=lambda *args: False
    )
    [retry] = spider.request_failed(failure)
    assert retry.meta["playwright"] is True
    response = HtmlResponse(
        url=retry.url, body=b"<body>contact@example.com</body>", request=retry
    )
    [item] = list(spider.parse_contact(response, **retry.cb_kwargs))
    assert item["emails"] == ["contact@example.com", "home@example.com"]
    assert item["errors"] == [f"{contact.url}: failed"]


def test_browser_fallback_renders_javascript_and_respects_robots(tmp_path):
    with sync_playwright() as playwright:
        if not Path(playwright.chromium.executable_path).exists():
            pytest.skip("Playwright Chromium is not installed")

    paths = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            paths.append(self.path)
            pages = {
                "/robots.txt": "User-agent: *\nDisallow: /denied\n",
                "/static": "<body>static@example.com</body>",
                "/unstable": "<body>recovered@example.com</body>",
                "/dynamic": (
                    "<body><script>setTimeout(() => {"
                    "document.body.innerHTML = "
                    "'<a href=\"/dynamic-contact\">Contact</a>';}, 100);"
                    "</script></body>"
                ),
                "/dynamic-contact": (
                    "<body><script>setTimeout(() => {"
                    "document.body.innerHTML = 'dynamic@example.com';}, 100);"
                    "</script></body>"
                ),
            }
            failed_first_request = self.path == "/unstable" and paths.count(self.path) == 1
            self.send_response(200 if self.path in pages and not failed_first_request else 404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(pages.get(self.path, "").encode())

        def log_message(self, format, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever)
    thread.start()
    output = tmp_path / "contacts.json"
    try:
        script = """
import sys
from scrapy.crawler import CrawlerProcess
from ingest.utils.scrapers.scrape_golf_course import GolfCourseContactSpider

class LocalSpider(GolfCourseContactSpider):
    @staticmethod
    def normalize_url(url):
        return url

base = sys.argv[1]
process = CrawlerProcess(settings={
    "ROBOTSTXT_OBEY": True,
    "USER_AGENT": "OpenGolfDataContactBot/1.0",
    "LOG_LEVEL": "ERROR",
    "DOWNLOAD_HANDLERS": {
        "http": "scrapy_playwright.handler.ScrapyPlaywrightDownloadHandler",
        "https": "scrapy_playwright.handler.ScrapyPlaywrightDownloadHandler",
    },
    "TWISTED_REACTOR": "twisted.internet.asyncioreactor.AsyncioSelectorReactor",
    "PLAYWRIGHT_MAX_PAGES_PER_CONTEXT": 2,
    "PLAYWRIGHT_DEFAULT_NAVIGATION_TIMEOUT": 15000,
    "FEEDS": {sys.argv[2]: {"format": "json"}},
})
process.crawl(LocalSpider, courses=[
    ("static", base + "/static"),
    ("dynamic", base + "/dynamic"),
    ("unstable", base + "/unstable"),
    ("denied", base + "/denied"),
])
process.start()
"""
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                script,
                f"http://127.0.0.1:{server.server_port}",
                str(output),
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert result.returncode == 0, result.stderr
        items = {item["id"]: item for item in json.loads(output.read_text())}
        assert set(items) == {"static", "dynamic", "unstable", "denied"}
        assert items["static"]["emails"] == ["static@example.com"]
        assert items["dynamic"]["emails"] == ["dynamic@example.com"]
        assert items["unstable"]["emails"] == ["recovered@example.com"]
        assert items["unstable"]["errors"]
        assert items["denied"]["errors"]
        assert paths.count("/static") == 1
        assert paths.count("/dynamic") == 2
        assert paths.count("/unstable") == 2
        assert "/denied" not in paths
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def test_scraper_passes_course_ids_and_exports_fields(monkeypatch):
    import scrapy.crawler
    import ingest.utils.helpers

    data = pa.table(
        {
            "id": ["course-1", "course-2", "course-1", "course-3", "course-4"],
            "website": ["example.com", "example.com", "example.com", None, ""],
        }
    )
    monkeypatch.setattr(ingest.utils.helpers, "query_gcs", lambda **kwargs: data)
    captured = {}

    class FakeCrawlerProcess:
        def __init__(self, settings):
            captured["settings"] = settings

        def crawl(self, spider, **kwargs):
            captured["spider"] = spider
            captured["courses"] = kwargs["courses"]

        def start(self):
            captured["started"] = True

    monkeypatch.setattr(scrapy.crawler, "CrawlerProcess", FakeCrawlerProcess)
    runpy.run_module("run_scraper", run_name="__main__")

    assert captured["spider"] is GolfCourseContactSpider
    assert captured["courses"] == [
        ("course-1", "example.com"),
        ("course-2", "example.com"),
    ]
    assert captured["settings"]["FEEDS"]["contacts.csv"]["fields"] == [
        "id", "website", "redirect_url", "emails", "phones", "addresses", "errors",
        "created_at",
    ]
    assert captured["started"]
    assert captured["settings"]["DOWNLOAD_HANDLERS"]["https"] == (
        "scrapy_playwright.handler.ScrapyPlaywrightDownloadHandler"
    )


def test_scraper_fails_explicitly_when_query_fails(monkeypatch):
    import ingest.utils.helpers

    monkeypatch.setattr(ingest.utils.helpers, "query_gcs", lambda **kwargs: None)
    with pytest.raises(RuntimeError, match="Failed to query course contacts from GCS"):
        runpy.run_module("run_scraper", run_name="__main__")
