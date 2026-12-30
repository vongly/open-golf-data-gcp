# Course contact scraper

Install the project dependencies and Chromium before running the scraper:

```sh
uv sync
uv run playwright install chromium
uv run python run_scraper.py
```

On Linux, Playwright may also require system libraries; see
the [Playwright installation guide](https://playwright.dev/python/docs/intro#installing-playwright).

The scraper first uses Scrapy. It retries failed requests once with Playwright,
except for DNS and robots.txt failures, and renders the site with Playwright
if the Scrapy crawl finds no contacts and DNS resolution succeeded.
Each course still produces one row; request failures remain in its `errors`
column even if a retry succeeds. Playwright waits one second after the page's
DOM loads, so content that appears later may not be captured.

Scrapy checks robots.txt for scheduled page requests, including fallback
requests. Browser-initiated subrequests and redirects are not individually
checked by Scrapy's robots middleware.
