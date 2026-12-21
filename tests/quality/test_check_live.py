"""make check-live: the walk through a live site, here against the site of the tests."""

import hashlib
import json
import re

import httpx
import pytest

from community_insights import version
from scripts import check_live
from scripts.check_live import LiveCheck

pytestmark = pytest.mark.django_db

SIGN_IN_PAGE = "/accounts/login/"
VISITOR = "198.51.100.9"  # the address of the check


@pytest.fixture(autouse=True)
def _visitor(settings):
    """The counts of the check start at 0."""
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def client():
    """Django's client: the check sees the redirects as the live site answers them.

    Returns:
        The client.
    """
    from django.test import Client

    return Client()


def django_transport(client, answers=None):
    """Answer the requests of the check with the Django test client.

    Args:
        client: The test client of Django.
        answers: Answers to give instead, by path, such as a 502 while the site starts.

    Returns:
        The transport for httpx.
    """

    def handle(request: httpx.Request) -> httpx.Response:
        """Answer with the test client, or with the answers given."""
        path = request.url.raw_path.decode()
        waiting = (answers or {}).get(request.url.path)
        if waiting:
            return waiting.pop(0) if len(waiting) > 1 else waiting[0]
        # as behind the nginx of the container, from a public address
        answer = client.get(
            path,
            HTTP_USER_AGENT=request.headers.get("user-agent", ""),
            HTTP_X_FORWARDED_FOR=VISITOR,
        )
        body = b"".join(answer.streaming_content) if answer.streaming else answer.content
        return httpx.Response(answer.status_code, headers=dict(answer.items()), content=body)

    return httpx.MockTransport(handle)


def check(client, answers=None, commit="", wait=0.0) -> LiveCheck:
    """The check of the site of the tests.

    Args:
        client: The test client of Django.
        answers: Answers to give instead, by path.
        commit: The commit the site must run.
        wait: How long to wait for it.

    Returns:
        The check.
    """
    transport = httpx.Client(transport=django_transport(client, answers))
    return LiveCheck("http://testserver", client=transport, wait=wait, commit=commit)


@pytest.fixture(autouse=True)
def no_pause(monkeypatch):
    """The waits of the check take no time."""
    monkeypatch.setattr(check_live.time, "sleep", lambda seconds: None)


def test_the_site_of_the_tests_passes(world, client, capsys):
    """Every public page, the pages of a public repository, robots.txt and the errors."""
    live = check(client)
    assert live.run() == 0, live.failures
    out = capsys.readouterr().out
    assert "scope /s/o~r/" in out
    for page in ("/", "/explore/", "/about/", "/robots.txt", SIGN_IN_PAGE):
        assert live.checked[page] == 200, page
    for page in ("/s/o~r/", "/s/o~r/trends/?last=30", "/s/o~r/chart/trend-pr.svg?last=30"):
        assert live.checked[page] == 200, page
    assert live.checked["/badge/s/o~r.svg"] == 200
    assert "ok   403 /s/o~r/ (crawler)" in out
    assert "ok   200 /about/ (crawler)" in out
    assert "data/nothing.csv (limit after 11, counted 198.51.100.9)" in out
    assert re.search(r"~nothing/ \(limit after \d+, counted 198\.51\.100\.9\)", out)


def test_it_waits_while_the_site_starts(world, client):
    """502 of nginx while gunicorn starts: the check waits and goes on."""
    answers = {"/health/": [httpx.Response(502), httpx.Response(502)]}
    starting = check(client, answers, wait=60)
    answers["/health/"].append(httpx.Response(200, text="ok"))
    assert starting.wait_until_up(pause=0)


def test_it_waits_for_the_commit_pushed(world, client, capsys):
    """The old container answers until the new one runs: the check waits for the commit."""
    live = check(client, commit="0" * 40, wait=0)
    assert not live.wait_until_up(pause=0)
    assert "does not name the commit 000000000000" in live.failures[0]
    running = version.get().get("commit", "")
    if running:  # a checkout with git: the about page names its commit
        assert check(client, commit=running).wait_until_up(pause=0)


def test_a_site_that_does_not_start(world, client):
    """No answer within the time is a failure."""
    live = check(client, {"/health/": [httpx.Response(503)]})
    assert live.run() == 1
    assert "not up in 0 s" in live.failures[0]


def test_failures_are_reported(world, client):
    """A page that breaks, a page that asks to sign in, robots.txt that allows everything."""
    live = check(
        client,
        {
            "/s/o~r/trends/": [httpx.Response(500, text="Server Error")],
            "/about/": [httpx.Response(302, headers={"location": SIGN_IN_PAGE})],
            "/robots.txt": [httpx.Response(200, text="User-agent: *\nAllow: /\n")],
        },
    )
    assert live.run() == 1
    text = "\n".join(live.failures)
    assert "500 /s/o~r/trends/?last=30" in text
    assert "/about/  (public, but asks to sign in)" in text
    assert "expected Disallow: /s/" in text


def test_explore_without_a_public_repository(user, client):
    """Without a public repository there are no statistics to open."""
    live = check(client)
    live.check_scope(client.get("/explore/").content.decode())
    assert "no public repository to open" in live.failures[0]


def test_a_missing_page_of_nginx_is_not_the_page_of_the_site(world, client):
    """The error pages must be those of the site, not of the proxy in front of it."""
    live = check(client, {"/s/1/": [httpx.Response(404, text="<center>nginx</center>")]})
    live.expect("/s/1/", 302)
    live.expect("/no-such-page/", 404)
    assert live.failures == ["FAIL 404 /s/1/  (expected 302)"]


def test_a_busy_page_is_tried_again(world, client):
    """A 502 of nginx while the first statistics are computed after a deploy, then the page."""
    answers = {"/s/o~r/replies/": [httpx.Response(502), httpx.Response(504)]}
    live = check(client, answers)
    answers["/s/o~r/replies/"].append(httpx.Response(200, text="replies"))
    live.check_page("/s/o~r/replies/")
    assert live.checked["/s/o~r/replies/"] == 200 and not live.failures


def test_a_page_that_stays_busy_fails(world, client):
    """Three busy answers: the last one is the failure."""
    live = check(client, {"/s/o~r/replies/": [httpx.Response(502)]})
    live.check_page("/s/o~r/replies/")
    assert live.failures == ["FAIL 502 /s/o~r/replies/  (expected 200)"]


def test_a_limit_that_counts_the_proxy_fails(world, client, settings):
    """Without the address of the visitor, all visitors would share one limit."""
    settings.DJANGO_WAF_TRUSTED_PROXIES = []  # the site counts 127.0.0.1, which it does not limit
    live = check(client)
    live.check_pages_limit()
    assert "expected 429 within 150 requests" in live.failures[0]


def test_a_page_of_a_limit_that_names_a_proxy_fails(world, client):
    """A 429 that counted the address of a proxy is a failure."""
    page = '<code class="visitor-address">172.20.0.5</code> VisitorPagesLimitReached'
    answer = httpx.Response(429, text=page, headers={"Retry-After": "60"})
    live = check(client, {"/s/x~y/": [answer]})
    live.check_limit("/s/x~y/", "VisitorPagesLimitReached")
    assert "counted 172.20.0.5: the proxies do not name the visitor" in live.failures[0]


def test_a_crawler_that_reads_the_statistics_fails(world, client):
    """Without the guard, the crawler would read the statistics."""
    live = check(client, {"/s/o~r/": [httpx.Response(200, text="statistics")]})
    live.check_crawlers()
    assert live.failures == ["FAIL 200 /s/o~r/ (crawler)  (expected 403)"]


def test_a_puzzle_of_django_waf_fails(world, client):
    """django-waf doubts the check: it cannot solve the puzzle, which is a failure."""
    answer = httpx.Response(302, headers={"location": "/waf/challenge/?next=/s/o~r/"})
    live = check(client, {"/s/o~r/": [answer]})
    live.check_page("/s/o~r/")
    assert live.failures == ["FAIL 302 /s/o~r/  (django-waf asks the check to solve a puzzle)"]


PUZZLE_SITE = "https://site.example"  # a name with a dot: cookies of "testserver" are not sent


def puzzle_page(heavy: bool) -> httpx.Response:
    """The page of the puzzle, as django-slow-bot-visitors shows it.

    Args:
        heavy: Whether the site is under heavy load.

    Returns:
        The answer.
    """
    note = '<p class="heavy-load">This site is under heavy load at the moment.</p>' if heavy else ""
    return httpx.Response(
        200,
        text=f'<main id="challenge" data-token="abc" data-difficulty="8" data-next="/s/o~r/" '
        f'data-post="https://site.example/waf/verify/">{note}</main>',
    )


def puzzle_site(heavy: bool, sent: list) -> httpx.Client:
    """A site under the puzzle until the check solves it.

    Args:
        heavy: Whether the site is under heavy load.
        sent: Gets the bodies of the solutions the check sends.

    Returns:
        The client of the check.
    """

    def handle(request: httpx.Request) -> httpx.Response:
        """The puzzle, its check, and the page for those with the cookie."""
        if request.url.path == "/waf/challenge/":
            return puzzle_page(heavy)
        if request.url.path == "/waf/verify/":
            sent.append(json.loads(request.content))
            passed = {"location": "/", "set-cookie": "waf_pass=ok; Path=/"}
            return httpx.Response(302, headers=passed)
        if request.headers.get("cookie") == "waf_pass=ok":
            return httpx.Response(200, text="statistics data-theme-choice")
        return httpx.Response(302, headers={"location": "/waf/challenge/?next=/s/o~r/"})

    return httpx.Client(transport=httpx.MockTransport(handle))


def test_under_heavy_load_the_check_solves_the_puzzle(capsys):
    """After a deploy the first statistics are slow: the site may ask everybody, the check too."""
    sent = []
    live = LiveCheck(PUZZLE_SITE, client=puzzle_site(True, sent), wait=0)
    assert live.check_page("/s/o~r/") is not None
    assert live.failures == []
    assert len(sent) == 1
    digest = hashlib.sha256(("abc" + sent[0]["nonce"]).encode()).digest()
    assert digest[0] == 0, "8 bits of zero"
    assert sent[0]["token"] == "abc"
    assert "heavy load: the check solved the puzzle (302)" in capsys.readouterr().out
    live.check_page("/about/")
    assert len(sent) == 1, "the cookie is kept: the puzzle is solved once"


def test_the_puzzle_without_heavy_load_still_fails():
    """At other times the site must not doubt the check: it does not solve that puzzle."""
    sent = []
    live = LiveCheck(PUZZLE_SITE, client=puzzle_site(False, sent), wait=0)
    live.check_page("/s/o~r/")
    assert sent == []
    assert live.failures == ["FAIL 302 /s/o~r/  (django-waf asks the check to solve a puzzle)"]


def test_a_solution_the_site_refuses_fails(capsys):
    """A refused solution: the check does not try again and the page fails."""

    def handle(request: httpx.Request) -> httpx.Response:
        """The puzzle, and a refusal of each solution."""
        if request.url.path == "/waf/challenge/":
            return puzzle_page(True)
        if request.url.path == "/waf/verify/":
            return httpx.Response(400, json={"error": "Invalid"})
        return httpx.Response(302, headers={"location": "/waf/challenge/?next=/s/o~r/"})

    client = httpx.Client(transport=httpx.MockTransport(handle))
    live = LiveCheck(PUZZLE_SITE, client=client, wait=0)
    live.check_page("/s/o~r/")
    assert live.failures == ["FAIL 302 /s/o~r/  (django-waf asks the check to solve a puzzle)"]
    assert "heavy load: the check solved the puzzle (400)" in capsys.readouterr().out


def test_the_state_of_the_protection_against_bots(world, client):
    """The live site must run with Redis; the tests run without it, in memory."""
    assert not check(client).check_bots()  # nothing expected, nothing checked
    live = check(client)
    live.bots = "memory"
    live.check_bots()
    assert not live.failures
    live.bots = "redis"
    live.check_bots()
    assert live.failures == [
        "FAIL memory /about/ (protection against bots)  "
        "(expected redis: is REDIS_URL set, does Redis answer?)"
    ]
