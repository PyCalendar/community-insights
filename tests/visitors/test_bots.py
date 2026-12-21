"""The protection against bots: django-slow-bot-visitors on django-waf (BOTS of settings.py).

The other tests run without Redis, as development does: django-waf is off and the limits count
in memory. The tests ``waf`` turn django-waf on with a Redis of fakeredis, as the live site has.
"""

import os
import re
import subprocess
import sys

import pytest
from django.contrib.auth.models import User
from django_redis import get_redis_connection
from django_waf.enums import RuleAction, RuleType
from django_waf.testing.factories import BlockRuleFactory
from fakeredis import FakeConnection

pytestmark = pytest.mark.django_db

# copied from the log of insight.pycal.org, 2026-12-12 and 2026-12-13
META = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/145.0.0.0 Safari/537.36 (compatible; meta-webindexer/1.1 "
    "(+https://developers.facebook.com/docs/sharing/webmasters/crawler))"
)
FIREFOX = "Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0"
SLACK = "Slackbot-LinkExpanding 1.0 (+https://api.slack.com/robots)"
VISITOR = "198.51.100.7"


@pytest.fixture
def limits(settings):
    """Small limits of visitors.

    Returns:
        The settings.
    """
    rules = {
        "pages-minute": {"name": "pages-minute", "rate": "3/m"},
        "pages-hour": {"name": "pages-hour", "rate": "5/h"},
    }
    settings.VISITOR_PAGES_PER_MINUTE = 3
    settings.VISITOR_PAGES_PER_HOUR = 5
    settings.VISITOR_DOWNLOADS_PER_HOUR = 2
    settings.SLOW_BOT_VISITORS = {
        **settings.SLOW_BOT_VISITORS,
        "RULES": [
            rules.get(rule["name"], rule) | ({"rate": "2/h"} if rule["name"] == "downloads" else {})
            for rule in settings.SLOW_BOT_VISITORS["RULES"]
        ],
    }
    return settings


@pytest.fixture
def waf(settings, monkeypatch):
    """django-waf on, with Redis of fakeredis, as on the live site."""
    import django_waf.services.rule_engine as rule_engine

    settings.CACHES = {
        **settings.CACHES,
        "bots": {
            "BACKEND": "django_redis.cache.RedisCache",
            "LOCATION": "redis://redis:6379/0",
            "OPTIONS": {"CONNECTION_POOL_KWARGS": {"connection_class": FakeConnection}},
        },
    }
    settings.DJANGO_WAF_ENABLED = True
    get_redis_connection("bots").flushall()
    rule_engine._process_cache = None  # the rules of django-waf, kept in the process
    rule_engine._process_cache_version = -1
    yield
    get_redis_connection("bots").flushall()
    rule_engine._process_cache = None
    rule_engine._process_cache_version = -1


def visit(client, path, address=VISITOR, agent=FIREFOX):
    """A request through Caddy and the nginx of the container, which name the visitor."""
    return client.get(
        path, HTTP_X_FORWARDED_FOR=address, REMOTE_ADDR="127.0.0.1", HTTP_USER_AGENT=agent
    )


def test_the_tests_of_the_protection_and_of_django_waf_pass():
    """The tests of django-slow-bot-visitors and of the django-waf it pins, here.

    Three suites: the package, django-waf, and django-waf with the middleware of the package.
    """
    environment = {**os.environ, "SLOW_BOT_VISITORS_TEST_WORKERS": "2"}
    environment.pop("DJANGO_SETTINGS_MODULE", None)
    result = subprocess.run(  # noqa: S603 - this Python
        [sys.executable, "-m", "django_slow_bot_visitors.testsuite"],
        capture_output=True,
        text=True,
        env=environment,
        check=False,
        timeout=900,
    )
    assert result.returncode == 0, result.stdout[-5000:] + result.stderr[-2000:]
    assert len(re.findall(r"^\d+ passed", result.stdout, flags=re.MULTILINE)) == 3
    assert "All suites passed." in result.stdout


# crawlers


@pytest.mark.parametrize(
    "path", ["/s/o~r/", "/s/o~r/items/?sort=author", "/s/o~r/data/responses.ods", "/dashboard/"]
)
def test_a_crawler_gets_403_where_robots_txt_forbids(client, path):
    """meta-webindexer read the statistics although robots.txt forbids /s/."""
    response = visit(client, path, agent=META)
    assert response.status_code == 403
    assert response["Cache-Control"] == "no-store"
    assert b"Crawlers may not read this page" in response.content
    assert b"errors.visitors.CrawlerRefused" in response.content


@pytest.mark.parametrize("path", ["/", "/about/", "/explore/", "/robots.txt"])
def test_a_crawler_reads_what_robots_txt_allows(client, path):
    """The start page, About, Explore and robots.txt stay open for crawlers."""
    assert visit(client, path, agent=META).status_code == 200


@pytest.mark.parametrize("agent", [FIREFOX, SLACK, "", "Uptime-Kuma/2.0.2"])
def test_people_and_link_previews_are_not_refused(client, agent):
    """Browsers, the link previews of chats and monitors are not crawlers."""
    assert visit(client, "/s/nobody~nothing/", agent=agent).status_code == 404


def test_a_signed_in_crawler_is_not_refused(client):
    """Somebody signed in with the user agent of a crawler uses the site."""
    client.force_login(User.objects.create_user("ann"))
    assert visit(client, "/s/nobody~nothing/", agent=META).status_code == 404


def test_robots_txt_keeps_crawlers_from_the_challenge(client):
    """The page of the challenge of django-waf is no page to crawl."""
    assert "Disallow: /waf/" in client.get("/robots.txt").content.decode()


# limits of pages and downloads


def test_a_visitor_opens_some_pages_per_minute(client, limits):
    """The fourth page in a minute is refused with 429, the address and how to go on."""
    for _ in range(3):
        assert visit(client, "/about/").status_code == 200
    refused = visit(client, "/about/")
    assert refused.status_code == 429
    assert 0 < int(refused["Retry-After"]) <= 60
    assert b"Too many pages from this address" in refused.content
    assert VISITOR.encode() in refused.content
    assert b"/accounts/login/?next=/about/" in refused.content
    assert b"errors.visitors.VisitorPagesLimitReached" in refused.content


def test_each_address_counts_alone(client, limits):
    """Another visitor is not refused for the pages of the first."""
    for _ in range(4):
        visit(client, "/about/")
    assert visit(client, "/about/").status_code == 429
    assert visit(client, "/about/", "198.51.100.8").status_code == 200


def test_a_visitor_downloads_some_tables_per_hour(client, limits, settings):
    """Downloads count on their own, also those of tables that do not exist."""
    settings.SLOW_BOT_VISITORS = {
        **settings.SLOW_BOT_VISITORS,
        "RULES": [r for r in settings.SLOW_BOT_VISITORS["RULES"] if r["name"] == "downloads"],
    }
    for _ in range(2):
        assert visit(client, "/s/nobody~nothing/data/nothing.csv").status_code == 404
    refused = visit(client, "/s/nobody~nothing/contributors.ods")
    assert refused.status_code == 429
    assert b"Too many downloads from this address" in refused.content
    assert b"download 2 tables per hour" in refused.content
    assert visit(client, "/about/").status_code == 200


@pytest.mark.parametrize(
    "path",
    [
        "/health/",
        "/robots.txt",
        "/badge/s/nobody~nothing.svg",
        "/s/nobody~nothing/chart/trend-pr.svg",
        "/s/nobody~nothing/progress.json",
        "/documents/1/progress.json",
        "/accounts/login/",
        "/jsi18n/",
    ],
)
def test_what_pages_embed_and_signing_in_do_not_count(client, limits, path):
    """Badges, charts, polls and the pages to sign in stay open over the limit."""
    for _ in range(4):
        visit(client, "/about/")
    assert visit(client, "/about/").status_code == 429
    for _ in range(4):
        assert visit(client, path).status_code != 429


def test_people_who_are_signed_in_have_no_limit(client, limits):
    """Signed in, nobody is counted."""
    client.force_login(User.objects.create_user("ann"))
    for _ in range(6):
        assert visit(client, "/about/").status_code == 200


@pytest.mark.parametrize("address", ["172.20.0.1", "10.1.2.3", "192.168.1.1", "fd00::1"])
def test_addresses_of_proxies_are_not_counted(client, limits, address):
    """When the proxy names nobody, its address would limit all visitors together."""
    for _ in range(6):
        assert visit(client, "/about/", address).status_code == 200


def test_the_limits_are_settings(settings):
    """VISITOR_PAGES_PER_MINUTE and the others make the rules; 0 makes none."""
    names = [rule["name"] for rule in settings.SLOW_BOT_VISITORS["RULES"]]
    assert names == ["pages-minute", "pages-hour", "downloads"]
    assert settings.SLOW_BOT_VISITORS["RULES"][0]["rate"] == "60/m"


# django-waf, with Redis


def test_django_waf_is_off_without_redis(settings):
    """Without REDIS_URL, as in development and these tests, django-waf lets everything pass."""
    assert not settings.DJANGO_WAF_ENABLED


def test_a_blocked_address_gets_the_page_of_the_site(client, waf):
    """A rule of django-waf blocks an address: the error of the site, 403."""
    BlockRuleFactory(rule_type=RuleType.IP, pattern=VISITOR, action=RuleAction.BLOCK)
    refused = visit(client, "/about/")
    assert refused.status_code == 403
    assert b"Requests from this address are blocked" in refused.content
    assert b"errors.visitors.VisitorBlocked" in refused.content
    assert visit(client, "/about/", "198.51.100.8").status_code == 200


def test_a_challenge_for_pages_not_for_badges_charts_and_downloads(client, waf):
    """A visitor to be challenged solves a puzzle for pages; programs get the rest."""
    BlockRuleFactory(rule_type=RuleType.IP, pattern=VISITOR, action=RuleAction.CHALLENGE)
    page = visit(client, "/about/")
    assert page.status_code == 302
    assert page["Location"] == "/waf/challenge/?next=/about/"
    challenge = visit(client, page["Location"])
    assert challenge.status_code == 200
    assert b"<script>" not in challenge.content  # its script is a static file
    for path in (
        "/badge/s/nobody~nothing.svg",
        "/s/nobody~nothing/chart/trend-pr.svg",
        "/s/nobody~nothing/data/nothing.csv",
        "/health/",
        "/robots.txt",
    ):
        assert visit(client, path).status_code in (200, 404), path


def test_signed_in_people_pass_django_waf(client, waf):
    """People who are signed in are never challenged nor blocked."""
    BlockRuleFactory(rule_type=RuleType.IP, pattern=VISITOR, action=RuleAction.BLOCK)
    client.force_login(User.objects.create_user("ann"))
    assert visit(client, "/about/").status_code == 200


def test_the_limits_count_in_redis(client, limits, waf):
    """With Redis, the limits of all processes count together."""
    for _ in range(3):
        assert visit(client, "/about/").status_code == 200
    assert visit(client, "/about/").status_code == 429
    assert get_redis_connection("bots").keys("*slow-bot-visitors*")


def test_the_worker_runs_the_tasks_of_django_waf(waf):
    """The fetch worker runs django-waf's regular tasks, such as finding crawlers in its log."""
    from community_insights.pipeline.worker import bot_tasks

    ran = bot_tasks()
    assert "detect_anomalies" in ran
    assert bot_tasks() == []  # not due again yet


def test_without_django_waf_the_worker_runs_no_tasks():
    """Without Redis, there is nothing to run."""
    from community_insights.pipeline.worker import bot_tasks

    assert bot_tasks() == []


@pytest.mark.parametrize(
    "agent", ["curl/8.5.0", "python-requests/2.32.3", "python-httpx/0.28.1", "Wget/1.21.4"]
)
def test_programs_download_the_tables(client, agent):
    """Scripts download the tables, which robots.txt keeps crawlers from; the limits count them."""
    assert visit(client, "/s/nobody~nothing/data/nothing.csv", agent=agent).status_code == 404


def test_a_crawler_framework_is_refused(client):
    """Scrapy crawls: robots.txt applies to it."""
    agent = "Scrapy/2.13.3 (+https://scrapy.org)"
    assert visit(client, "/s/nobody~nothing/data/nothing.csv", agent=agent).status_code == 403


def test_about_names_the_state_of_the_protection(client, settings, waf):
    """About says that django-waf and the limits run with Redis, for the live check."""
    settings.REDIS_URL = "redis://redis:6379/0"
    page = client.get("/about/").content.decode()
    assert 'data-bot-protection="redis"' in page
    assert "django-waf and the limits of visitors, with Redis" in page


def test_about_without_redis(client):
    """Without REDIS_URL, as in development."""
    assert 'data-bot-protection="memory"' in client.get("/about/").content.decode()


def test_about_when_redis_does_not_answer(client, settings, monkeypatch):
    """REDIS_URL is set, but Redis does not answer: everybody passes, and About says so."""
    import django_redis

    def gone(alias):
        """A Redis that does not answer."""
        raise ConnectionError("no Redis")

    settings.REDIS_URL = "redis://redis:6379/0"
    monkeypatch.setattr(django_redis, "get_redis_connection", gone)
    page = client.get("/about/").content.decode()
    assert 'data-bot-protection="redis-unreachable"' in page


# heavy load


@pytest.fixture
def heavy(waf, settings):
    """The site is under heavy load: the slow answers of this minute are enough."""
    from django_slow_bot_visitors.load import Load

    settings.SLOW_BOT_VISITORS = {**settings.SLOW_BOT_VISITORS, "LOAD_SLOW_PER_MINUTE": 2}
    Load().record(30)
    Load().record(30)
    return Load()


def test_heavy_load_is_on_with_redis_only():
    """The setting: 10 slow answers in a minute with Redis; without Redis, never."""
    from django.conf import settings

    expected = settings.LOAD_SLOW_PER_MINUTE if settings.REDIS_URL else 0
    assert settings.SLOW_BOT_VISITORS["LOAD_SLOW_PER_MINUTE"] == expected
    assert settings.LOAD_SLOW_PER_MINUTE == 10 and settings.LOAD_HOLD_SECONDS == 600


def test_under_heavy_load_every_visitor_solves_the_puzzle(client, heavy):
    """Whoever they are: the puzzle says that the site is under heavy load."""
    page = visit(client, "/explore/?q=ical")
    assert page.status_code == 302
    assert page["Location"] == "/waf/challenge/?next=/explore/?q=ical"
    challenge = visit(client, page["Location"]).content.decode()
    assert "under heavy load" in challenge


def test_under_heavy_load_badges_charts_and_downloads_answer(client, heavy):
    """Programs and READMEs are not sent to the puzzle; the limits count them."""
    for path in (
        "/badge/s/nobody~nothing.svg",
        "/s/nobody~nothing/chart/trend-pr.svg",
        "/s/nobody~nothing/data/nothing.csv",
        "/health/",
        "/robots.txt",
        "/accounts/login/",
    ):
        assert visit(client, path).status_code != 302, path


def test_under_heavy_load_signed_in_people_pass(signed_in, heavy):
    """Signed in, the pages answer as usual."""
    assert visit(signed_in, "/about/").status_code == 200
