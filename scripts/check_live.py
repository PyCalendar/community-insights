"""Check a running site from outside, as a visitor who is not signed in.

Usage: ``make check-live``, or ``LIVE_URL=https://community.example.org make check-live``.
``LIVE_COMMIT`` (the CI sets the commit it pushed) makes the check wait for that version.

The check

1. waits while the site starts or is updated, up to ``LIVE_WAIT`` seconds: until ``/health/``
   answers 200 and, with ``LIVE_COMMIT``, ``/about/`` names that commit, so that the old
   container, which answers until the new one runs, does not pass the check;
2. opens the public pages and follows their links to other public pages;
3. takes the first public repository of Explore and opens its pages, a chart and its badge;
   only one, as each statistic is computed on request;
4. checks that robots.txt keeps crawlers away from the statistics;
5. checks that errors get the pages of the site: a missing page is 404, not 500, and the
   pages of signed in people ask to sign in;
6. checks that a crawler gets 403 for the statistics, which robots.txt forbids, and may read
   About;
7. with ``LIVE_BOTS`` (the CI sets ``redis``), checks that About names that state of the
   protection against bots: ``redis`` when django-waf and the limits use Redis;
8. checks the limits of visitors: first it downloads a table that does not exist, last it
   opens a page that does not exist, each until the site answers 429, which names the address
   it counted; that address must be the public one of the check, not the one of a proxy, or
   all visitors would share one limit. The address of the check may then open no pages for a
   minute.

Under heavy load (django-slow-bot-visitors) everybody who is not signed in solves the puzzle
of django-waf first, the check too: it solves it once, as a browser does, and keeps the
cookie. After a deploy the first statistics are slow enough to start it. The puzzle at other
times is a failure.

It only reads; the limits count missing pages, so nothing is computed.
"""

import hashlib
import html
import ipaddress
import itertools
import json
import os
import re
import sys
import time
import uuid
from collections import deque
from urllib.parse import urljoin, urlsplit

import httpx

DEFAULT_URL = "https://insight.pycal.org"
# the pages for everybody that the walk follows; the statistics are opened for one scope only
PUBLIC = re.compile(r"^/(|explore/|about/|health/|robots\.txt|favicon\.ico|accounts/login/)$")
SIGN_IN = "/accounts/login/"
CHALLENGE = (
    "/waf/challenge/"  # the puzzle in JavaScript of django-waf, which the check cannot solve
)
# under heavy load (django-slow-bot-visitors) every visitor solves the puzzle, the check too
HEAVY_LOAD = 'class="heavy-load"'
PUZZLE = re.compile(r'data-(token|difficulty|post)="([^"]*)"')
# a page of a public scope: where a project of public repositories leads
PUBLIC_SCOPE = re.compile(r"^(https?://[^/]+)?/s/(?!\d+(-\d+)*/|all/)[^/?]+/")
START = ["/", "/explore/", "/about/", "/health/", "/robots.txt", "/favicon.ico", SIGN_IN]
# the pages of a public scope, after /s/<scope>/
SCOPE_PAGES = [
    "",
    "trends/?last=30",
    "response-times/",
    "contributors/",
    "countries/",
    "languages/",
    "items/",
    "replies/",
    "reviews/",
    "suggestions/",
    "badges/",
    "chart/trend-pr.svg?last=30",
]
SCOPE = re.compile(r'href="/s/([^"/?]+)/"')
# what the pages of the site have, and the error pages of nginx do not
SITE_PAGE = "data-theme-choice"
TRIES = 4  # tries of a request that gets no answer, such as a timeout, or that of a busy site
# what nginx answers while gunicorn is busy, such as with the first statistics after a deploy
BUSY = (502, 503, 504)
# seconds between tries: after a release, two deploys follow each other and the first pages
# load the libraries of the statistics while the fetch worker reads what is new
RETRY_PAUSE = 30
# the user agent of the crawler that read the statistics of insight.pycal.org, 2026-12-12
CRAWLER = "meta-webindexer/1.1 (+https://developers.facebook.com/docs/sharing/webmasters/crawler)"
# requests until the site must answer 429: more than the pages of a minute (60) and the
# downloads of an hour (10) of a visitor, also when a window of the counts ends between
LIMIT_TRIES = 150
# the address the site counted, in its page of a limit
# the state of the protection against bots on About: redis, redis-unreachable or memory
BOTS = re.compile(r'data-bot-protection="([^"]*)"')
COUNTED = re.compile(r'class="visitor-address">([^<]+)<')
# the networks of proxies: an address counted from them means the proxies name no visitor
PROXIES = [
    ipaddress.ip_network(network)
    for network in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "::1/128")
]


def of_proxy(address: str) -> bool:
    """Whether an address is of a proxy in a private network, or none.

    Args:
        address: The address.

    Returns:
        True for private networks and what is no address.

    Examples:
        >>> of_proxy("172.20.0.5"), of_proxy("198.51.100.9"), of_proxy("")
        (True, False, True)
    """
    try:
        found = ipaddress.ip_address(address)
    except ValueError:
        return True
    return any(found in network for network in PROXIES if network.version == found.version)


def solve(token: str, difficulty: int) -> str:
    """The nonce that solves the puzzle of django-waf, as the browser finds it.

    SHA-256 of the token and the nonce must start with *difficulty* bits of zero.

    Args:
        token: The token of the puzzle.
        difficulty: The bits of zero.

    Returns:
        The nonce, as decimal digits.

    Examples:
        >>> nonce = solve("abc", 8)
        >>> hashlib.sha256(("abc" + nonce).encode()).digest()[0]
        0
    """
    for number in itertools.count():
        digest = hashlib.sha256(f"{token}{number}".encode()).digest()
        if int.from_bytes(digest) >> (256 - difficulty) == 0:
            return str(number)
    raise AssertionError("unreachable")


class LiveCheck:
    """Open the public pages of a site and check its error pages."""

    def __init__(
        self,
        url: str,
        client: httpx.Client | None = None,
        wait: float = 600,
        commit: str = "",
        bots: str = "",
    ):
        """The check of the site at *url*.

        Args:
            url: The address of the site, such as ``https://insight.pycal.org``.
            client: The HTTP client; one without redirects by default.
            wait: How long to wait for the site to start, in seconds.
            commit: The commit the site must run, "" for any.
            bots: The state of the protection against bots About must name, such as
                ``redis``; "" for any.
        """
        self.url = url.rstrip("/")
        # statistics of a large repository take a while when nothing is cached
        self.client = client or httpx.Client(timeout=120, follow_redirects=False)
        self.wait = wait
        self.commit = commit
        self.bots = bots
        self.failures: list[str] = []
        self.scope = ""
        self.checked: dict[str, int] = {}
        self.solved = False

    def report(self, ok: bool, status: int | str, path: str, note: str = "") -> None:
        """Print one result and keep the failures.

        Args:
            ok: Whether the result is as expected.
            status: The HTTP status, or what happened.
            path: The page.
            note: What was expected, for failures.
        """
        line = f"{'ok  ' if ok else 'FAIL'} {status} {path}" + (f"  ({note})" if note else "")
        print(line, flush=True)
        if not ok:
            self.failures.append(line)

    def get(self, path: str, agent: str = "") -> httpx.Response:
        """GET a page of the site, without following redirects.

        Args:
            path: The path, such as ``/about/``.
            agent: The user agent to send, "" for that of httpx.

        Returns:
            The answer; one with the status 599 and the reason if there was none after
            ``TRIES`` tries, such as after timeouts while the site is busy after a restart. A
            busy answer (``BUSY``, such as 502 when the first statistics after a deploy take
            longer than gunicorn waits) is tried again, too, and returned after the last try.
        """
        address = urljoin(self.url + "/", path.lstrip("/"))
        answer = None
        for attempt in range(TRIES):
            try:
                answer = self.client.get(address, headers={"User-Agent": agent} if agent else None)
                if self.heavy_load_solved(answer, agent):
                    answer = self.client.get(
                        address, headers={"User-Agent": agent} if agent else None
                    )
                if answer.status_code not in BUSY:
                    return answer
                reason = f"busy: {answer.status_code}"
            except httpx.TransportError as error:
                answer = None
                reason = f"{type(error).__name__}: {error}"
            print(f"retry {path}: {reason}", flush=True)
            if attempt + 1 < TRIES:
                time.sleep(RETRY_PAUSE)
        return answer if answer is not None else httpx.Response(599, text=reason)

    def heavy_load_solved(self, answer: httpx.Response, agent: str = "") -> bool:
        """Solve the puzzle once if the site is under heavy load, as a browser does.

        Under heavy load everybody who is not signed in solves the puzzle first, also the
        check, which is not signed in; after a deploy the first statistics are slow enough to
        start it. The puzzle at other times is still a failure (``check_page``).

        Args:
            answer: The answer to a request of the check.
            agent: The user agent of the request.

        Returns:
            True if the check solved the puzzle now and keeps the cookie for its requests.
        """
        location = answer.headers.get("location", "")
        if self.solved or answer.status_code not in (301, 302) or CHALLENGE not in location:
            return False
        headers = {"User-Agent": agent} if agent else None
        page = self.client.get(urljoin(self.url + "/", location.lstrip("/")), headers=headers)
        if HEAVY_LOAD not in page.text:
            return False
        found = {name: html.unescape(value) for name, value in PUZZLE.findall(page.text)}
        nonce = solve(found.get("token", ""), int(found.get("difficulty", "0") or 0))
        post = urljoin(self.url + "/", found.get("post", "/waf/verify/"))
        sent = self.client.post(
            post,
            content=json.dumps({"token": found.get("token", ""), "nonce": nonce, "next": "/"}),
            headers={"Content-Type": "application/json", **(headers or {})},
        )
        self.solved = sent.status_code in (301, 302)
        print(f"heavy load: the check solved the puzzle ({sent.status_code})", flush=True)
        return self.solved

    def running(self) -> str:
        """What keeps the check waiting, "" when the site runs the version wanted.

        Returns:
            Why it waits, such as ``/health/ 502``.
        """
        status = self.get("/health/").status_code
        if status != 200:
            return f"/health/ {status}"
        if self.commit and self.commit not in self.get("/about/").text:
            return f"/about/ does not name the commit {self.commit[:12]} yet"
        return ""

    def wait_until_up(self, pause: float = 10) -> bool:
        """Wait while the site starts, and until it runs the commit wanted.

        Args:
            pause: Seconds between the tries.

        Returns:
            True when it is up within the time.
        """
        end = time.monotonic() + self.wait
        while True:
            reason = self.running()
            if not reason:
                note = f"up with {self.commit}" if self.commit else "up"
                self.report(True, 200, "/health/", note)
                return True
            if time.monotonic() >= end:
                self.report(False, reason, "/health/", f"not up in {self.wait:g} s")
                return False
            print(f"wait: {reason}", flush=True)
            time.sleep(pause)

    @staticmethod
    def links(html: str) -> list[str]:
        """The paths of the links of a page to pages of the same site.

        Args:
            html: The page.

        Returns:
            The paths, without queries and fragments, each once, in their order.

        Examples:
            >>> LiveCheck.links('<a href="/about/">a</a> <a href="https://x.org/">b</a>'
            ...                 '<a href="/explore/#top">c</a> <a href="/about/?next=/">d</a>')
            ['/about/', '/explore/']
        """
        found = []
        for href in re.findall(r'href="([^"]+)"', html):
            parts = urlsplit(href.replace("&amp;", "&"))
            if parts.scheme or parts.netloc or not parts.path.startswith("/"):
                continue
            if parts.path not in found:
                found.append(parts.path)
        return found

    def check_page(self, path: str) -> str | None:
        """Open a public page: it must open without signing in, without an error.

        Args:
            path: The page, with its parameters.

        Returns:
            The text of the page, or None if it failed or redirected.
        """
        response = self.get(path)
        self.checked[path] = response.status_code
        location = response.headers.get("location", "")
        if response.status_code == 200:
            if "Traceback" in response.text or "Server Error" in response.text:
                self.report(False, 200, path, "the page shows a server error")
                return None
            self.report(True, 200, path)
            return response.text
        if response.status_code in (301, 302) and SIGN_IN in location:
            self.report(False, response.status_code, path, "public, but asks to sign in")
        elif response.status_code in (301, 302) and CHALLENGE in location:
            self.report(
                False, response.status_code, path, "django-waf asks the check to solve a puzzle"
            )
        elif response.status_code in (301, 302, 307, 308):
            target = urlsplit(urljoin(self.url + path, location))
            same = f"{target.scheme}://{target.netloc}" == self.url
            self.report(same, response.status_code, path, "" if same else f"leaves to {location}")
        else:
            self.report(False, response.status_code, path, "expected 200")
        return None

    def walk(self) -> str:
        """Open the public pages and follow their links to other public pages.

        Returns:
            The page Explore, "" if it did not open.
        """
        queue = deque(START)
        seen = set(START)
        explore = ""
        while queue:
            path = queue.popleft()
            text = self.check_page(path) or ""
            if path == "/explore/":
                explore = text
            for link in self.links(text):
                if link not in seen and PUBLIC.match(link):
                    seen.add(link)
                    queue.append(link)
        return explore

    def check_scope(self, explore: str) -> None:
        """Open the pages of the first public repository of Explore, a chart and its badge.

        Args:
            explore: The page Explore.
        """
        found = SCOPE.search(explore)
        if not found:
            self.report(False, "-", "/explore/", "no public repository to open")
            return
        scope = self.scope = found.group(1)
        print(f"scope /s/{scope}/", flush=True)
        for page in SCOPE_PAGES:
            self.check_page(f"/s/{scope}/{page}")
        self.check_page(f"/badge/s/{scope}.svg")

    def check_robots(self) -> None:
        """robots.txt keeps crawlers away from the statistics."""
        response = self.get("/robots.txt")
        kept = response.status_code == 200 and "Disallow: /s/" in response.text
        note = "" if kept else "expected Disallow: /s/"
        self.report(kept, response.status_code, "/robots.txt (rules)", note)

    def expect(self, path: str, status: int, public: bool = False) -> None:
        """Check the answer of a page that is not public or does not exist.

        Args:
            path: The page.
            status: The status that is right: 302 must ask to sign in, 404 must be the
                page of the site, not of nginx.
            public: Whether a 302 may also lead to the same page of a public scope: a
                project whose repositories are all public.
        """
        response = self.get(path)
        ok = response.status_code == status
        note = f"expected {status}"
        if ok and status == 302:
            # the admin sends to its own sign in first, which asks to sign in on the site
            location = response.headers.get("location", "")
            ok = SIGN_IN in location or location.startswith("/admin/login/")
            ok = ok or bool(public and PUBLIC_SCOPE.match(location))
            note = "expected to ask to sign in" + (" or the public page" if public else "")
        elif ok and status == 404:
            ok = SITE_PAGE in response.text
            note = "expected the error page of the site"
        self.report(ok, response.status_code, path, "" if ok else note)

    def check_errors(self) -> None:
        """Errors get the pages of the site; the pages of signed in people ask to sign in."""
        unknown = uuid.uuid4().hex[:12]
        self.expect(f"/no-page-{unknown}/x/y/", 404)
        self.expect(f"/s/nobody-{unknown}~nothing/", 404)
        self.expect("/about/licenses/no-such-license/", 404)
        for path in ("/dashboard/", "/dashboard/github/", "/messages/", "/admin/"):
            self.expect(path, 302)
        self.expect("/s/1/", 302, public=True)  # or the public page of its repositories

    def check_bots(self) -> None:
        """About names the state of the protection against bots that the site must have."""
        if not self.bots:
            return
        found = BOTS.search(self.get("/about/").text)
        state = found.group(1) if found else "none"
        ok = state == self.bots
        note = "" if ok else f"expected {self.bots}: is REDIS_URL set, does Redis answer?"
        self.report(ok, state, "/about/ (protection against bots)", note)

    def check_crawlers(self) -> None:
        """A crawler gets 403 for the statistics, which robots.txt forbids, and reads About."""
        scope = self.scope or "o~r"
        refused = self.get(f"/s/{scope}/", agent=CRAWLER)
        ok = refused.status_code == 403 and "CrawlerRefused" in refused.text
        self.report(ok, refused.status_code, f"/s/{scope}/ (crawler)", "" if ok else "expected 403")
        allowed = self.get("/about/", agent=CRAWLER)
        ok = allowed.status_code == 200
        self.report(ok, allowed.status_code, "/about/ (crawler)", "" if ok else "expected 200")

    def check_limit(self, path: str, error: str) -> None:
        """Open a page until the site answers 429; it must name a public address.

        Args:
            path: The page, one that does not exist, so that nothing is computed.
            error: The name of the error the page of 429 must link to.
        """
        for tries in range(1, LIMIT_TRIES + 1):
            response = self.get(path)
            if response.status_code == 429:
                break
        else:
            note = f"expected 429 within {LIMIT_TRIES} requests"
            self.report(False, response.status_code, f"{path} (limit)", note)
            return
        found = COUNTED.search(response.text)
        address = found.group(1) if found else ""
        if error not in response.text or "Retry-After" not in response.headers:
            self.report(False, 429, f"{path} (limit)", f"expected the page of {error}")
        elif of_proxy(address):
            note = f"counted {address or 'no address'}: the proxies do not name the visitor"
            self.report(False, 429, f"{path} (limit)", note)
        else:
            self.report(True, 429, f"{path} (limit after {tries}, counted {address})")

    def check_downloads_limit(self) -> None:
        """The limit of downloads of visitors; first, before the pages count up to their limit."""
        unknown = uuid.uuid4().hex[:12]
        path = f"/s/nobody-{unknown}~nothing/data/nothing.csv"
        self.check_limit(path, "VisitorDownloadsLimitReached")

    def check_pages_limit(self) -> None:
        """The limit of pages of visitors; last, as it refuses the check for a minute."""
        unknown = uuid.uuid4().hex[:12]
        self.check_limit(f"/s/nobody-{unknown}~nothing/", "VisitorPagesLimitReached")

    def run(self) -> int:
        """Check the site.

        Returns:
            The exit code: 0 if everything is right.
        """
        print(f"Checking {self.url}", flush=True)
        if not self.wait_until_up():
            return 1
        self.check_downloads_limit()
        self.check_scope(self.walk())
        self.check_robots()
        self.check_errors()
        self.check_bots()
        self.check_crawlers()
        self.check_pages_limit()
        print(f"{len(self.checked)} public pages, {len(self.failures)} failures", flush=True)
        for line in self.failures:
            print(line, flush=True)
        return 1 if self.failures else 0


if __name__ == "__main__":
    check = LiveCheck(
        os.environ.get("LIVE_URL") or DEFAULT_URL,
        wait=float(os.environ.get("LIVE_WAIT", 600)),
        commit=os.environ.get("LIVE_COMMIT", ""),
        bots=os.environ.get("LIVE_BOTS", ""),
    )
    sys.exit(check.run())
