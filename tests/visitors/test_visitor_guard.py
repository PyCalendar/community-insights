"""Visitors without an account may open some pages and download some tables per address."""

import pytest
from django.contrib.auth.models import User
from django.core.cache import cache

from community_insights.visitor_guard import is_internal

pytestmark = pytest.mark.django_db

VISITOR = "198.51.100.7"


@pytest.fixture(autouse=True)
def _limits(settings):
    """Small limits, one trusted proxy, an empty cache."""
    cache.clear()
    settings.TRUSTED_PROXIES = 1
    settings.VISITOR_PAGES_PER_MINUTE = 3
    settings.VISITOR_PAGES_PER_HOUR = 5
    settings.VISITOR_DOWNLOADS_PER_HOUR = 2
    yield
    cache.clear()


def get(client, path, address=VISITOR):
    """Open a page as a visitor at an address, behind the nginx of the container."""
    return client.get(path, HTTP_X_FORWARDED_FOR=address)


def test_a_visitor_opens_some_pages_per_minute(client):
    """The fourth page in a minute is refused with 429, the address and how to go on."""
    for _ in range(3):
        assert get(client, "/about/").status_code == 200
    refused = get(client, "/about/")
    assert refused.status_code == 429
    assert refused["Retry-After"] == "60"
    assert b"Too many pages from this address" in refused.content
    assert VISITOR.encode() in refused.content
    assert b"/accounts/login/?next=/about/" in refused.content
    assert b"errors.visitors.VisitorPagesLimitReached" in refused.content


def test_a_visitor_opens_some_pages_per_hour(client, settings):
    """Over the limit of the hour, the visitor waits for the next hour."""
    settings.VISITOR_PAGES_PER_MINUTE = 0
    for _ in range(5):
        assert get(client, "/about/").status_code == 200
    refused = get(client, "/about/")
    assert refused.status_code == 429
    assert refused["Retry-After"] == "3600"


def test_each_address_counts_alone(client):
    """Another visitor is not refused for the pages of the first."""
    for _ in range(4):
        get(client, "/about/")
    assert get(client, "/about/").status_code == 429
    assert get(client, "/about/", "198.51.100.8").status_code == 200


def test_a_visitor_downloads_some_tables_per_hour(client, settings):
    """Downloads count on their own, also those of tables that do not exist."""
    settings.VISITOR_PAGES_PER_MINUTE = 0
    settings.VISITOR_PAGES_PER_HOUR = 0
    for _ in range(2):
        assert get(client, "/s/nobody~nothing/data/nothing.csv").status_code == 404
    refused = get(client, "/s/nobody~nothing/contributors.ods")
    assert refused.status_code == 429
    assert refused["Retry-After"] == "3600"
    assert b"Too many downloads from this address" in refused.content
    assert get(client, "/about/").status_code == 200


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
def test_what_pages_embed_and_signing_in_do_not_count(client, path):
    """Badges, charts, polls and the pages to sign in stay open over the limit."""
    for _ in range(4):
        get(client, "/about/")
    assert get(client, "/about/").status_code == 429
    for _ in range(4):
        assert get(client, path).status_code != 429


def test_people_who_are_signed_in_have_no_limit(client):
    """Signed in, nobody is counted."""
    client.force_login(User.objects.create_user("ann"))
    for _ in range(6):
        assert get(client, "/about/").status_code == 200


@pytest.mark.parametrize("address", ["172.20.0.5", "10.1.2.3", "192.168.1.1", "fd00::1"])
def test_addresses_of_proxies_are_not_counted(client, address):
    """When the proxy names nobody, its address would limit all visitors together."""
    for _ in range(6):
        assert get(client, "/about/", address).status_code == 200


def test_without_the_proxies_nobody_is_counted(client, settings):
    """The test client comes from 127.0.0.1, an address of the machine itself."""
    settings.TRUSTED_PROXIES = 0
    for _ in range(6):
        assert get(client, "/about/").status_code == 200


def test_a_limit_of_0_is_none(client, settings):
    """0 switches a limit off."""
    settings.VISITOR_PAGES_PER_MINUTE = 0
    settings.VISITOR_PAGES_PER_HOUR = 0
    for _ in range(6):
        assert get(client, "/about/").status_code == 200


@pytest.mark.parametrize(
    ("address", "internal"),
    [
        ("172.20.0.5", True),
        ("127.0.0.1", True),
        ("::1", True),
        ("fe80::1", True),
        ("no address", True),
        ("203.0.113.9", False),
        ("8.8.8.8", False),
        ("2a03:2880:f800::1", False),
    ],
)
def test_internal_addresses(address, internal):
    """Private, loopback and link-local networks are of proxies."""
    assert is_internal(address) is internal
