"""Find publicly listed contact details for golf course websites."""

# Standard-library tools for JSON, patterns, and URLs.
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from urllib.parse import unquote, urldefrag, urljoin, urlsplit, urlunsplit

# Scrapy handles HTTP requests, crawling, and exporting results.
import scrapy
from scrapy.exceptions import CannotResolveHostError, IgnoreRequest
from scrapy.http import HtmlResponse
from scrapy.spidermiddlewares.httperror import HttpError
from scrapy_playwright.page import PageMethod
from twisted.internet.error import DNSLookupError


# Patterns identify candidate email addresses, phone numbers, and relevant links.
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE_RE = re.compile(
    r"""
    (?<![\w\d])
    (?:\+\d{1,3}[\s.-]*|1[\s.-]+)?   # Optional country code.
    (?:\(\d{2,4}\)|\d{2,4})         # Area code or first group.
    [\s.-]*\d{3,4}[\s.-]*\d{3,4}    # Remaining digits.
    (?:\s*(?:ext\.?|x)\s*\d{1,6})?  # Optional extension.
    (?!\w)
    """,
    re.IGNORECASE | re.VERBOSE,
)
ADDRESS_RE = re.compile(
    r"\b\d{1,6}[ \t]+(?:[A-Za-z0-9.'#-]+[ \t]+){1,6}"
    r"(?:street|st|road|rd|avenue|ave|drive|dr|lane|ln|"
    r"boulevard|blvd|way|court|ct|circle|cir|parkway|pkwy|trail|trl)"
    r"\b\.?(?:[ \t]*,[ \t]*[A-Za-z][A-Za-z .'-]*,"
    r"[ \t]*[A-Za-z]{2}(?:[ \t]+\d{5}(?:-\d{4})?)?)?",
    re.IGNORECASE,
)
CONTACT_LINK_RE = re.compile(
    r"\b(contact|about|location|hours|clubhouse)\b", re.IGNORECASE
)
# Limit how many additional pages are fetched for each input website.
MAX_CONTACT_PAGES = 5


@dataclass
class WebsiteResults:
    # One instance is shared by all requests for a single input URL.
    id: str
    website: str
    emails: set[str] = field(default_factory=set)
    phones: set[str] = field(default_factory=set)
    addresses: set[str] = field(default_factory=set)
    errors: list[str] = field(default_factory=list)
    pending: int = 1
    home_host: str | None = None
    redirect_url: str | None = None
    browser_home_attempted: bool = False
    dns_failed_hosts: set[str] = field(default_factory=set)


class GolfCourseContactSpider(scrapy.Spider):
    # Scrapy uses this name to identify the spider.
    name = "golf_course_contacts"

    def __init__(self, courses, *args, **kwargs):
        # Store the user-supplied URLs for the initial requests.
        super().__init__(*args, **kwargs)
        if not courses:
            raise ValueError("Provide at least one website URL")
        self.courses = []
        for course_id, url in courses:
            if not isinstance(url, str) or not self.valid_website(self.normalize_url(url)):
                raise ValueError(f"Invalid HTTP(S) URL: {url}")
            self.courses.append((course_id, url.strip()))

    async def start(self):
        for course_id, url in self.courses:
            # Each input gets separate results and a count of outstanding requests.
            state = WebsiteResults(id=course_id, website=url)
            # Fetch the supplied page; allow repeated URLs as separate inputs.
            try:
                request = scrapy.Request(
                    self.normalize_url(url),
                    callback=self.parse_home,
                    errback=self.request_failed,
                    cb_kwargs={"state": state},
                    meta={"is_home_request": True},
                    dont_filter=True,
                )
            except ValueError as exc:
                message = f"{url}: {exc}"
                self.logger.warning("Invalid URL: %s", message)
                state.errors.append(message)
                state.browser_home_attempted = True
                yield self.finish(state)
                continue
            yield request

    def collect_contacts(self, response, state):
        # Search body text, excluding script, style, and noscript content.
        for text in response.xpath(
            "//body//text()[not(ancestor::script or ancestor::style or ancestor::noscript)]"
        ).getall():
            self.add_matches(state, text)

        # Address elements and schema.org address properties can contain multiple lines.
        for element in response.xpath('//address | //*[@itemprop="address"]'):
            address = " ".join(element.xpath(".//text()").getall()).strip()
            if address:
                state.addresses.add(" ".join(address.split()))

        # Extract contact details from mailto: and tel: links, decoding escapes.
        for href in response.css("a::attr(href)").getall():
            if href.lower().startswith(("mailto:", "tel:")):
                contact = unquote(href.split(":", 1)[1].split("?", 1)[0])
                self.add_matches(state, contact)

        # Also search structured JSON-LD, without treating all scripts as page text.
        for script in response.xpath(
            '//script[contains(translate(@type, "ABCDEFGHIJKLMNOPQRSTUVWXYZ", '
            '"abcdefghijklmnopqrstuvwxyz"), "application/ld+json")]/text()'
        ).getall():
            try:
                data = json.loads(script)
            except json.JSONDecodeError:
                # Ignore malformed structured data but report it in the log.
                self.logger.warning("Invalid JSON-LD on %s", response.url)
                continue
            self.structured_contacts(data, state)

    def parse_home(self, response, state):
        # Scrapy follows redirects before passing the final response here.
        if response.meta.get("redirect_urls") or (
            response.meta.get("playwright") and response.url != response.request.url
        ):
            state.redirect_url = self.remove_url_parameters(response.url)

        # Record non-HTML responses rather than trying to parse them as pages.
        if not isinstance(response, HtmlResponse):
            state.errors.append(f"Not an HTML page: {response.url}")
            item = self.finish(state)
            if item is not None:
                yield item
            return

        # Extract contacts from the initial page and remember its final host.
        self.collect_contacts(response, state)
        state.home_host = urlsplit(response.url).hostname
        links = self.find_contact_links(response, state.home_host)

        # Count follow-up requests before yielding them so the result is emitted last.
        state.pending += len(links)
        for target in links:
            yield scrapy.Request(
                target,
                callback=self.parse_contact,
                errback=self.request_failed,
                cb_kwargs={"state": state},
                meta=self.browser_meta() if response.meta.get("playwright") else {},
                dont_filter=True,
            )
        item = self.finish(state)
        if item is not None:
            yield item

    def find_contact_links(self, response, home_host):
        # Find distinct same-host links whose text or path suggests contact details.
        seen = {urldefrag(response.url)[0]}
        links = []
        for link in response.css("a[href]"):
            href = link.attrib["href"].strip()
            label = " ".join(link.xpath(".//text()").getall())
            # Resolve relative links and remove fragments; skip malformed URLs.
            try:
                path = urlsplit(href).path
                target = urldefrag(urljoin(response.url, href))[0]
            except ValueError:
                continue
            if not CONTACT_LINK_RE.search(f"{label} {path}"):
                continue
            if not self.valid_website(target) or urlsplit(target).hostname != home_host:
                continue
            if target in seen:
                continue
            seen.add(target)
            links.append(target)
            if len(links) == MAX_CONTACT_PAGES:
                break
        return links

    def parse_contact(self, response, state):
        # Do not collect data if a contact link redirected to another host.
        if urlsplit(response.url).hostname != state.home_host:
            state.errors.append(
                f"Contact page redirected to another host: {response.url}"
            )
        elif isinstance(response, HtmlResponse):
            self.collect_contacts(response, state)
        else:
            state.errors.append(f"Not an HTML page: {response.url}")
        item = self.finish(state)
        if item is not None:
            yield item

    def request_failed(self, failure):
        # Preserve request errors in the output and mark the request as finished.
        state = failure.request.cb_kwargs["state"]
        if failure.request.meta.get("is_home_request") and failure.request.meta.get(
            "redirect_urls"
        ):
            state.redirect_url = self.remove_url_parameters(failure.request.url)
        if failure.check(HttpError):
            detail = f"HTTP {failure.value.response.status}"
        else:
            detail = failure.getErrorMessage()
        message = f"{failure.request.url}: {detail}"
        self.logger.warning("Request failed: %s", message)
        state.errors.append(message)
        if not failure.request.meta.get("playwright"):
            if failure.check(CannotResolveHostError, DNSLookupError):
                host = urlsplit(failure.request.url).hostname
                if host:
                    state.dns_failed_hosts.add(host)
            elif failure.check(IgnoreRequest) and not failure.check(HttpError):
                if failure.request.meta.get("is_home_request"):
                    state.browser_home_attempted = True
            else:
                is_home = failure.request.meta.get("is_home_request", False)
                if is_home:
                    state.browser_home_attempted = True
                yield failure.request.replace(
                    meta={**self.browser_meta(), "is_home_request": is_home},
                    dont_filter=True,
                )
                return
        item = self.finish(state)
        if item is not None:
            yield item

    @staticmethod
    def browser_meta():
        return {
            "playwright": True,
            "playwright_page_goto_kwargs": {"wait_until": "domcontentloaded"},
            "playwright_page_methods": [PageMethod("wait_for_timeout", 1000)],
        }

    @staticmethod
    def remove_url_parameters(url):
        # Keep the path and fragment, but remove query parameters.
        return urlunsplit(urlsplit(url)._replace(query=""))

    @staticmethod
    def normalize_url(url):
        # Use HTTPS for inputs without a protocol and upgrade HTTP inputs.
        url = url.strip()
        if url.startswith("//"):
            url = f"https:{url}"
        elif "://" not in url:
            url = f"https://{url}"
        # Remove whitespace around the host, including just after "://".
        parts = urlsplit(url)
        scheme = "https" if parts.scheme.lower() == "http" else parts.scheme
        return urlunsplit(parts._replace(scheme=scheme, netloc=parts.netloc.strip()))

    @staticmethod
    def valid_website(url):
        # Accept only HTTP(S) URLs with a hostname, no credentials, and a valid port.
        try:
            parts = urlsplit(url)
            return (
                parts.scheme.lower() in ("http", "https")
                and bool(parts.hostname)
                and parts.username is None
                and parts.password is None
                and parts.port != 0
            )
        except ValueError:
            return False

    @staticmethod
    def add_matches(state, text):
        # Save unique email candidates in lowercase.
        for email in EMAIL_RE.findall(text):
            state.emails.add(email.lower())

        # Keep phone candidates with 7-15 digits, excluding any extension.
        for match in PHONE_RE.finditer(text):
            phone = match.group().strip()
            number = re.split(r"\s*(?:ext\.?|x)\s*", phone, flags=re.I)[0]
            digits = re.sub(r"\D", "", number)
            if 7 <= len(digits) <= 15:
                state.phones.add(phone)

        # Find street-address candidates in ordinary page text.
        for match in ADDRESS_RE.finditer(text):
            state.addresses.add(match.group().strip())

    def structured_contacts(self, value, state):
        # Walk nested JSON-LD objects and lists for contact and address fields.
        if isinstance(value, dict):
            if value.get("@type") == "PostalAddress":
                self.add_structured_address(value, state)
            for key, child in value.items():
                if key.lower() in ("telephone", "email") and isinstance(child, str):
                    self.add_matches(state, child)
                elif key.lower() == "address":
                    if isinstance(child, str) and child.strip():
                        state.addresses.add(" ".join(child.split()))
                    elif isinstance(child, dict):
                        self.add_structured_address(child, state)
                self.structured_contacts(child, state)
        elif isinstance(value, list):
            for child in value:
                self.structured_contacts(child, state)

    @staticmethod
    def add_structured_address(address, state):
        # Combine available postal address fields in their usual order.
        parts = []
        for key in ("streetAddress", "addressLocality", "addressRegion",
                    "postalCode", "addressCountry"):
            value = address.get(key)
            if isinstance(value, dict):
                value = value.get("name")
            if isinstance(value, str) and value.strip():
                parts.append(" ".join(value.split()))
        if parts:
            state.addresses.add(", ".join(parts))

    def finish(self, state):
        # Emit one record only when all requests for this input have completed.
        state.pending -= 1
        if state.pending == 0:
            if (
                not (state.emails or state.phones or state.addresses)
                and not state.browser_home_attempted
                and urlsplit(self.normalize_url(state.website)).hostname not in state.dns_failed_hosts
                and state.home_host not in state.dns_failed_hosts
            ):
                state.browser_home_attempted = True
                state.pending = 1
                return scrapy.Request(
                    self.normalize_url(state.website),
                    callback=self.parse_home,
                    errback=self.request_failed,
                    cb_kwargs={"state": state},
                    meta={**self.browser_meta(), "is_home_request": True},
                    dont_filter=True,
                )
            return {
                "id": state.id,
                "website": state.website,
                "redirect_url": state.redirect_url,
                "emails": sorted(state.emails),
                "phones": sorted(state.phones),
                "addresses": sorted(state.addresses),
                "errors": sorted(state.errors),
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        return None

