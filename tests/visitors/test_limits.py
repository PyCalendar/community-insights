"""Visitors without an account may add and read only some repositories per address and hour."""

import pytest
from django.core.cache import cache
from django.test import RequestFactory
from django_slow_bot_visitors.address import ClientAddress

from community_insights.models import FetchJob, Repository

from ..fakes import FakeClient, item, repo

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _limits(settings):
    """Small limits for visitors, an empty cache."""
    cache.clear()
    settings.VISITOR_SUBMITS_PER_HOUR = 2
    settings.VISITOR_FETCHES_PER_HOUR = 1
    yield
    cache.clear()


@pytest.fixture
def github(monkeypatch):
    """A fake GitHub with three repositories."""
    fake = FakeClient(
        repositories=[repo("new/a"), repo("new/b"), repo("new/c")],
        issues=[item(1, "a", "2026-01-01T00:00:00Z")],
    )
    monkeypatch.setattr("community_insights.github.Client", lambda token: fake)
    return fake


def submit(client, target, address="203.0.113.1"):
    """Submit a repository from an address."""
    return client.post(
        "/explore/submit/", {"target": target}, follow=True, HTTP_X_FORWARDED_FOR=address
    )


def test_a_visitor_adds_only_some_repositories_per_hour(world, client, github):
    """A visitor adds only some repositories per hour."""
    submit(client, "new/a")
    submit(client, "new/b")
    refused = submit(client, "new/c")
    assert b"Too many requests from this address" in refused.content
    assert not Repository.objects.filter(full_name="new/c").exists()
    submit(client, "new/c", address="203.0.113.2")
    assert Repository.objects.filter(full_name="new/c").exists(), "another address"


def test_people_with_an_account_have_no_limit(world, signed_in, github):
    """People with an account have no limit."""
    for name in ("new/a", "new/b", "new/c"):
        submit(signed_in, name)
    assert Repository.objects.filter(full_name__startswith="new/").count() == 3


def test_a_visitor_reads_only_some_repositories_per_hour(world, client, github):
    """A visitor reads only some repositories per hour."""
    address = {"HTTP_X_FORWARDED_FOR": "198.51.100.7"}
    client.post("/s/o~empty/fetch/", {"next": "/s/o~empty/"}, **address)
    assert FetchJob.objects.filter(user=None).count() == 1
    refused = client.post("/s/o~empty/fetch/", {"next": "/s/o~empty/"}, follow=True, **address)
    assert b"Too many requests from this address" in refused.content
    assert FetchJob.objects.filter(user=None).count() == 1


def test_no_limit_with_zero(world, client, github, settings):
    """No limit with zero."""
    settings.VISITOR_SUBMITS_PER_HOUR = 0
    for name in ("new/a", "new/b", "new/c"):
        submit(client, name)
    assert Repository.objects.filter(full_name__startswith="new/").count() == 3


@pytest.mark.parametrize(
    ("peer", "forwarded", "address"),
    [
        ("127.0.0.1", "", "127.0.0.1"),
        ("127.0.0.1", "203.0.113.1", "203.0.113.1"),
        ("127.0.0.1", "6.6.6.6, 203.0.113.1", "203.0.113.1"),  # the first one can be made up
        ("127.0.0.1", "6.6.6.6, 203.0.113.1, 172.20.0.5", "203.0.113.1"),  # behind Caddy
        ("198.51.100.1", "6.6.6.6", "198.51.100.1"),  # no trusted proxy: its word does not count
    ],
)
def test_the_address_of_the_visitor(peer, forwarded, address):
    """The address of the visitor, behind the proxies of private networks (django-waf)."""
    request = RequestFactory().get("/", REMOTE_ADDR=peer, HTTP_X_FORWARDED_FOR=forwarded)
    assert ClientAddress.of(request) == address


def test_the_limit_ends_after_an_hour(world, client, github, monkeypatch):
    """The counts are in windows of an hour: the next one allows again."""
    from django_slow_bot_visitors import counter

    now = counter.time.time()
    submit(client, "new/a")
    submit(client, "new/b")
    assert b"Too many requests" in submit(client, "new/c").content
    monkeypatch.setattr(counter.time, "time", lambda: now + 3601)
    submit(client, "new/c")
    assert Repository.objects.filter(full_name="new/c").exists()


def test_the_actions_are_counted_apart(world, client, github):
    """Adding repositories does not use up the fetches."""
    submit(client, "new/a")
    submit(client, "new/b")
    address = {"HTTP_X_FORWARDED_FOR": "203.0.113.1"}
    client.post("/s/o~empty/fetch/", {"next": "/s/o~empty/"}, **address)
    assert FetchJob.objects.filter(user=None).count() == 1


def test_a_made_up_forwarded_address_does_not_escape_the_limit(world, client, github):
    """Only the address the trusted proxy added counts, not those the visitor sends."""
    submit(client, "new/a", address="1.1.1.1, 203.0.113.5")
    submit(client, "new/b", address="2.2.2.2, 203.0.113.5")
    refused = submit(client, "new/c", address="3.3.3.3, 203.0.113.5")
    assert b"Too many requests from this address" in refused.content


def test_the_limit_is_counted_per_action_and_kept_after_an_error(world, client, github):
    """A refused request does not reset the count."""
    for name in ("new/a", "new/b", "new/c", "new/c"):
        last = submit(client, name)
    assert b"Too many requests from this address" in last.content
