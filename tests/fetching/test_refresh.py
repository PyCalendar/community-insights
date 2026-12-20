"""A signed-in person on the page of replies queues a fetch of what changed; nothing waits."""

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


def test_visitors_queue_nothing(outdated):
    """Not signed in: opening a page never queues a fetch, whatever tokens there are."""
    AccessTokenFactory(user=outdated["user"])
    AccessTokenFactory(shared_percent=10)
    assert not pipeline.refresh(repositories(), None, VISITOR, reason="test")
    assert not pipeline.refresh(repositories(), outdated["user"], VISITOR, reason="test")
    assert not FetchJob.objects.exists()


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


def test_visitors_of_the_page_of_replies_queue_nothing(outdated, client):
    """A visitor sees what is stored; even tokens allowed for public pages are not used."""
    from community_insights.models import TokenGrant

    token = AccessTokenFactory(user=outdated["user"], shared_percent=10)
    TokenGrant.objects.create(token=token, kind=TokenGrant.PAGES, scope="o~r", percent=10)
    assert client.get("/s/o~r/replies/").status_code == 200
    assert client.get("/s/o~r/replies/cid/").status_code == 200
    assert not FetchJob.objects.exists()


def test_badges_queue_nothing_and_are_kept_an_hour(outdated, client):
    """Badges show what the last fetch read: no fetch, with any tokens."""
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
