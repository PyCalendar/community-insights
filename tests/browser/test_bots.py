"""A visitor whom django-waf doubts: the puzzle in JavaScript before the pages (BOTS)."""

import types

import pytest
from django_redis import get_redis_connection
from django_waf.enums import RuleAction, RuleType
from django_waf.testing.factories import BlockRuleFactory
from fakeredis import FakeConnection
from playwright.sync_api import expect


@pytest.fixture
def challenged(site, settings, monkeypatch):
    """django-waf on, with Redis of fakeredis; this browser has to solve the puzzle.

    Returns:
        The site.
    """
    import django_waf.services.rule_engine as rule_engine
    from django_slow_bot_visitors import counter

    settings.CACHES = {
        **settings.CACHES,
        "bots": {
            "BACKEND": "django_redis.cache.RedisCache",
            "LOCATION": "redis://redis:6379/0",
            "OPTIONS": {"CONNECTION_POOL_KWARGS": {"connection_class": FakeConnection}},
        },
    }
    settings.DJANGO_WAF_ENABLED = True
    settings.DJANGO_WAF_CHALLENGE_DIFFICULTY = 12  # quick: the test checks the way
    monkeypatch.setattr(counter, "time", types.SimpleNamespace(time=lambda: 3600 * 500_000.0))
    get_redis_connection("bots").flushall()
    rule_engine._process_cache = None
    rule_engine._process_cache_version = -1
    BlockRuleFactory(rule_type=RuleType.IP, pattern="127.0.0.1", action=RuleAction.CHALLENGE)
    yield site
    get_redis_connection("bots").flushall()
    rule_engine._process_cache = None
    rule_engine._process_cache_version = -1


def test_the_browser_solves_the_puzzle_and_shows_the_page(challenged):
    """The browser solves the puzzle by itself and comes to the page, once."""
    page, url = challenged.page, challenged.url
    page.goto(f"{url}/about/")
    expect(page).to_have_url(f"{url}/about/", timeout=30_000)
    expect(page.get_by_role("heading", name="About Contributor Community Insights")).to_be_visible()
    page.goto(f"{url}/explore/")  # solved once: no puzzle again
    expect(page).to_have_url(f"{url}/explore/")


def test_without_javascript_the_puzzle_offers_to_sign_in(browser, challenged):
    """A browser without JavaScript reads why, in its language, and can sign in."""
    context = browser.new_context(java_script_enabled=False, locale="de-DE")
    page = context.new_page()
    page.goto(f"{challenged.url}/about/")
    expect(page.get_by_role("heading", name="Einen Moment, bitte")).to_be_visible()
    expect(page.get_by_role("link", name="Anmelden")).to_have_attribute(
        "href", "/accounts/login/?next=%2Fabout%2F"
    )
    context.close()
