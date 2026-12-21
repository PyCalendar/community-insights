"""Pages and badges queue a fetch of what changed, never waiting: signed in after 15 minutes,
visitors and badges after a day, one check for the requests that come together."""

from datetime import timedelta

import pytest
from django.contrib.auth.models import AnonymousUser
from django.utils import timezone

from community_insights import pipeline
from community_insights.models import FetchJob, Repository

from ..data import replies_client
from ..factories import AccessTokenFactory, FetchJobFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def outdated(replied, monkeypatch):
    """o/r was read an hour ago; GitHub answers with the fake of the replies.

    Returns:
        The data of ``replied``.
    """
    Repository.objects.update(fetched_at=timezone.now() - timedelta(hours=1))
    monkeypatch.setattr("community_insights.github.Client", lambda token, *a, **k: replies_client())
    return replied


@pytest.fixture
def stale(outdated):
    """o/r was read two days ago: longer than AUTO_FETCH_STALE_HOURS.

    Returns:
        The data of ``replied``.
    """
    Repository.objects.update(fetched_at=timezone.now() - timedelta(days=2))
    return outdated


def repositories():
    """All repositories, as a page passes them.

    Returns:
        The query.
    """
    return Repository.objects.all()


VISITOR = AnonymousUser()


def test_an_outdated_repository_is_fetched_with_the_tokens_of_the_owner(outdated):
    """The owner has a token and opens the page: a fetch with it is queued."""
    AccessTokenFactory(user=outdated["user"])
    assert pipeline.refresh(repositories(), outdated["user"], outdated["user"], reason="test")
    job = FetchJob.objects.get()
    assert (job.user, job.reason) == (outdated["user"], "test")


def test_signed_in_people_use_the_shared_tokens_of_public_pages(outdated):
    """A public page of a signed-in person fetches with the points others share."""
    AccessTokenFactory(shared_percent=10)
    assert pipeline.refresh(repositories(), None, outdated["user"], reason="test")
    assert FetchJob.objects.get().user is None


def test_visitors_queue_nothing_for_what_was_read_in_the_last_day(outdated):
    """Not signed in, read an hour ago: no fetch, whatever tokens there are."""
    AccessTokenFactory(user=outdated["user"])
    AccessTokenFactory(shared_percent=10)
    assert not pipeline.refresh(repositories(), None, VISITOR, reason="test")
    assert not pipeline.refresh(repositories(), outdated["user"], VISITOR, reason="test")
    assert not FetchJob.objects.exists()


def test_visitors_queue_one_fetch_for_what_is_older_than_a_day(stale, settings):
    """Read two days ago: the first visit queues a fetch, the next ones do not."""
    AccessTokenFactory(shared_percent=10)
    settings.FETCH_WORKER = "external-separate-container"
    assert pipeline.refresh(repositories(), None, VISITOR, reason="test")
    assert not pipeline.refresh(repositories(), None, VISITOR, reason="test"), "it waits already"
    assert FetchJob.objects.get().status == FetchJob.QUEUED


def test_the_time_of_visitors_is_configurable(stale, settings):
    """AUTO_FETCH_STALE_HOURS: more than two days, or 0 for never."""
    AccessTokenFactory(shared_percent=10)
    settings.AUTO_FETCH_STALE_HOURS = 72
    assert not pipeline.refresh(repositories(), None, VISITOR, reason="test")
    settings.AUTO_FETCH_STALE_HOURS = 0
    assert not pipeline.refresh(repositories(), None, VISITOR, reason="test")
    assert not FetchJob.objects.exists()


def test_requests_at_the_same_time_wait_for_one_check():
    """While a check runs, another request waits for it and gets its result."""
    from django.core.cache import caches

    from community_insights.pipeline.single_flight import SingleFlight

    cache = caches["bots"]
    cache.set("single-flight:k", 1)  # another request checks now
    waited = []

    def done(seconds):
        """The other request finishes its check: it queued a fetch."""
        waited.append(seconds)
        cache.delete("single-flight:k")
        cache.set("single-flight:k:done", True)

    flight = SingleFlight(sleep=done)
    assert flight.run("k", lambda: pytest.fail("the check runs once"))
    assert waited, "it waited"


def test_the_first_request_checks_and_frees_the_lock():
    """The check runs, its result is kept for those waiting, the lock is free again."""
    from django.core.cache import caches

    from community_insights.pipeline.single_flight import SingleFlight

    ran = []
    assert not SingleFlight().run("k", lambda: ran.append(1) or False)
    assert SingleFlight().run("k", lambda: ran.append(2) or True)
    assert ran == [1, 2]
    assert caches["bots"].get("single-flight:k") is None


def test_a_check_that_never_ends_does_not_hold_up_the_others():
    """After LONGEST seconds of waiting, a request goes on with what is stored."""
    from django.core.cache import caches

    from community_insights.pipeline import single_flight

    caches["bots"].set("single-flight:k", 1)
    times = iter([0.0, 1.0, single_flight.LONGEST + 1])
    flight = single_flight.SingleFlight(sleep=lambda s: None, clock=lambda: next(times))
    assert not flight.run("k", lambda: pytest.fail("not this one"))


def test_without_tokens_nothing_is_fetched(outdated):
    """No token, nothing shared: nothing is queued."""
    assert not pipeline.refresh(repositories(), None, outdated["user"], reason="test")
    assert not pipeline.refresh(repositories(), outdated["user"], outdated["user"], reason="t")
    assert not FetchJob.objects.exists()


def test_without_points_left_nothing_is_fetched(outdated):
    """A token that used its points of this hour queues no fetch."""
    token = AccessTokenFactory(user=outdated["user"], shared_percent=0)
    token.hour_started = timezone.now()
    token.used_in_hour = token.max_points
    token.save()
    assert not pipeline.refresh(repositories(), outdated["user"], outdated["user"], reason="t")
    assert not FetchJob.objects.exists()


def test_fresh_and_never_read_repositories_are_not_fetched(replied):
    """Read a minute ago, or never: a never read one needs the page Fetch."""
    user = replied["user"]
    AccessTokenFactory(user=user)
    assert not pipeline.refresh(repositories(), user, user, reason="test")
    Repository.objects.update(fetched_at=None)
    assert not pipeline.refresh(repositories(), user, user, reason="test")
    assert not FetchJob.objects.exists()


def test_a_recent_job_is_not_repeated(outdated):
    """A job of the last minutes, also a failed one, is not queued again."""
    AccessTokenFactory(user=outdated["user"])
    FetchJobFactory(repository=outdated["repository"], status=FetchJob.FAILED)
    assert not pipeline.refresh(repositories(), outdated["user"], outdated["user"], reason="t")
    assert FetchJob.objects.count() == 1


def test_the_page_never_waits_for_the_fetch(outdated, settings):
    """The worker is elsewhere: the job is queued and the page goes on at once."""
    AccessTokenFactory(user=outdated["user"])
    settings.FETCH_WORKER = "external-separate-container"  # nobody runs the job here
    assert pipeline.refresh(repositories(), outdated["user"], outdated["user"], reason="test")
    assert FetchJob.objects.get().status == FetchJob.QUEUED, "the worker reads it later"


def test_the_page_of_replies_queues_a_fetch_for_signed_in_people(outdated, signed_in, settings):
    """The page shows what is stored at once, with the progress bar of the queued fetch."""
    AccessTokenFactory(user=outdated["user"])
    settings.FETCH_WORKER = "external-separate-container"
    page = signed_in.get(f"/s/{outdated['project'].pk}/replies/").content.decode()
    job = FetchJob.objects.get()
    assert job.reason_url == "/s/o~r/replies/", "the public address"
    assert job.status == FetchJob.QUEUED
    assert 'hx-get="/s/o~r/progress.json"' in page, "the progress bar follows it"
    assert "read just now" not in page


def test_visitors_of_the_page_of_replies_queue_nothing_within_a_day(outdated, client):
    """A visitor sees what is stored, read an hour ago."""
    from community_insights.models import TokenGrant

    token = AccessTokenFactory(user=outdated["user"], shared_percent=10)
    TokenGrant.objects.create(token=token, kind=TokenGrant.PAGES, scope="o~r", percent=10)
    assert client.get("/s/o~r/replies/").status_code == 200
    assert client.get("/s/o~r/replies/cid/").status_code == 200
    assert not FetchJob.objects.exists()


def test_visitors_of_the_page_of_replies_queue_a_fetch_after_a_day(stale, client, settings):
    """Read two days ago: the visit queues one fetch with the tokens for public pages."""
    from community_insights.models import TokenGrant

    token = AccessTokenFactory(user=stale["user"], shared_percent=0)
    TokenGrant.objects.create(token=token, kind=TokenGrant.PAGES, scope="o~r", percent=10)
    settings.FETCH_WORKER = "external-separate-container"
    client.get("/s/o~r/replies/")
    client.get("/s/o~r/replies/cid/")
    job = FetchJob.objects.get()
    assert (job.use_kind, job.use_scope, job.status) == ("pages", "o~r", FetchJob.QUEUED)


def test_badges_queue_nothing_within_a_day_and_are_kept_an_hour(outdated, client):
    """Badges show what the last fetch read, an hour ago: no fetch."""
    from community_insights.models import TokenGrant

    token = AccessTokenFactory(user=outdated["user"], shared_percent=10)
    TokenGrant.objects.create(token=token, kind=TokenGrant.BADGES, scope="o", percent=10)
    response = client.get("/badge/s/o~r/replies/cid.svg")
    assert response.status_code == 200
    assert response["Cache-Control"] == "public, max-age=3600"
    again = client.get("/badge/s/o~r/replies/cid.svg", HTTP_IF_NONE_MATCH=response["ETag"])
    assert again.status_code == 304, "kept until the data changes"
    secret = outdated["project"].badge_token
    assert client.get(f"/badge/{secret}/replies/cid.svg").status_code == 200
    assert not FetchJob.objects.exists()
    page = client.get("/s/o~r/badges/cid/").content.decode()
    assert "keep each badge for one hour" in page
    assert "It shows what the last fetch read." in page


def test_the_badge_of_a_project_fetches_after_a_day_with_the_tokens_of_its_owner(stale, client):
    """The secret badge fetches with the tokens of whoever made the project."""
    AccessTokenFactory(user=stale["user"])
    token = stale["project"].badge_token
    assert client.get(f"/badge/{token}/replies/cid.svg").status_code == 200
    assert FetchJob.objects.get().user == stale["user"]


def test_a_public_badge_fetches_after_a_day_with_the_tokens_allowed_for_it(stale, client):
    """A token allowed for the badges of the owner o: the badge of o~r fetches with it."""
    from community_insights.models import TokenGrant

    token = AccessTokenFactory(user=stale["user"], shared_percent=0)
    TokenGrant.objects.create(token=token, kind=TokenGrant.BADGES, scope="o", percent=10)
    assert client.get("/badge/s/o~r/replies/cid.svg").status_code == 200
    job = FetchJob.objects.get()
    assert (job.user, job.use_kind, job.use_scope, job.use_login) == (None, "badges", "o~r", "cid")


def test_a_suggestion_badge_fetches_after_a_day(stale, client):
    """The badge of suggestions checks as the badge of replies does."""
    AccessTokenFactory(shared_percent=10)
    assert client.get("/badge/s/o~r/suggestions/cid.svg").status_code == 200
    assert FetchJob.objects.get().user is None


def test_public_pages_read_with_the_tokens_allowed_for_them(outdated, signed_in):
    """A token allowed for the public pages of o~r: a signed-in person's page fetches with it."""
    from community_insights.models import TokenGrant

    token = AccessTokenFactory(user=outdated["user"], shared_percent=0)
    TokenGrant.objects.create(token=token, kind=TokenGrant.PAGES, scope="o~r", percent=10)
    signed_in.get("/s/o~r/replies/")
    job = FetchJob.objects.get()
    assert (job.use_kind, job.use_scope, job.status) == ("pages", "o~r", FetchJob.DONE)


def test_visitors_fetch_with_the_tokens_allowed_for_them(outdated, client):
    """Update of a visitor in o~r uses the grants for its visitors: a click, not a visit."""
    from community_insights.models import TokenGrant

    token = AccessTokenFactory(user=outdated["user"], shared_percent=0)
    TokenGrant.objects.create(token=token, kind=TokenGrant.VISITORS, scope="o~r", percent=10)
    client.post("/s/o~r/fetch/", {"action": "now", "next": "/s/o~r/"})
    job = FetchJob.objects.get()
    assert (job.user, job.use_kind, job.use_scope) == (None, "visitors", "o~r")
    assert job.status == FetchJob.DONE
