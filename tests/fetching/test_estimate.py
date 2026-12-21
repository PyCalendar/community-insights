"""The estimate of a fetch and how complete the data is."""

from datetime import timedelta

import pytest
from django.utils import timezone

from community_insights import pipeline
from community_insights.models import Item
from community_insights.sync import store_repository
from community_insights.sync.store import changed
from tests.factories import FetchJobFactory

from ..fakes import FakeClient, item, repo, run

pytestmark = pytest.mark.django_db


def test_estimate_first_fetch_and_later(user):  # noqa: F811
    """Estimate first fetch and later."""
    repository = store_repository(repo("o/r"))
    client = FakeClient(prs=[item(i, "a", "2026-01-01T00:00:00Z", reviews=[]) for i in range(120)])
    (estimate,) = run(pipeline.estimate, [repository], client)
    assert (estimate.prs, estimate.issues, estimate.cached) == (120, 0, 0)
    assert estimate.points >= 3  # three pages at least
    repository.refresh_from_db()
    assert repository.prs_total == 120
    repository.prs_synced_until = timezone.now()
    assert pipeline.points_for(repository, 120, 0, 120) == 3  # read before: only changes


def test_estimate_of_a_repository_the_token_cannot_see(user):  # noqa: F811
    """Estimate of a repository the token cannot see."""
    repository = store_repository(repo("o/secret"))
    (estimate,) = run(pipeline.estimate, [repository], FakeClient(hidden={"o/secret"}))
    assert estimate.prs is None and estimate.points == 0


def test_completeness_without_and_with_data(user):  # noqa: F811
    """Completeness without and with data."""
    repository = store_repository(repo("o/r"))
    data = pipeline.completeness([repository])
    assert data["percent"] == 0 and data["total"] is None and data["seconds_left"] is None
    repository.prs_total, repository.issues_total = 4, 0
    repository.save()
    Item.objects.create(
        repository=repository,
        kind="pr",
        number=1,
        state="open",
        created_at=timezone.now(),
        updated_at=timezone.now(),
    )
    changed(repository)  # as the store notes its writes: the kept count is counted again
    data = pipeline.completeness([repository])
    assert (data["percent"], data["items"], data["total"]) == (25, 1, 4)
    assert pipeline.completeness([])["percent"] == 100


def test_empty_repository_is_complete(user):  # noqa: F811
    """Empty repository is complete."""
    repository = store_repository(repo("o/empty"))
    repository.prs_total = repository.issues_total = 0
    repository.save()
    assert pipeline.completeness([repository])["percent"] == 100


def test_nearly_complete_data_is_not_100_percent(user):  # noqa: F811
    """1968 of 1971 items are 99 %, rounded down: 100 % means nothing is missing."""
    repository = store_repository(repo("o/many"))
    repository.prs_total, repository.issues_total = 1971, 0
    repository.save()
    Item.objects.bulk_create(
        Item(
            repository=repository,
            kind="pr",
            number=number,
            state="open",
            created_at=timezone.now(),
            updated_at=timezone.now(),
        )
        for number in range(1, 1969)
    )
    data = pipeline.completeness([repository])
    assert (data["percent"], data["items"], data["total"]) == (99, 1968, 1971)
    assert pipeline.sources([repository])[0].percent == 99


def test_seconds_left(user):  # noqa: F811
    """Seconds left."""
    job = FetchJobFactory(user=user, repository__full_name="o/r", items_expected=200, items_done=0)
    assert pipeline.seconds_left([job]) == pytest.approx(200 / pipeline.ITEMS_PER_SECOND)
    waiting = FetchJobFactory(
        user=user,
        repository__full_name="o/w",
        items_expected=0,
        not_before=timezone.now() + timedelta(seconds=60),
    )
    assert pipeline.seconds_left([waiting]) == pytest.approx(60, abs=2)


def test_the_estimate_counts_the_review_threads(user):  # noqa: F811
    """The threads of 120 pull requests: 12 requests of 10, 5 points each; later the changes."""
    from community_insights.pipeline.estimate import THREAD_POINTS, threads_points

    repository = store_repository(repo("o/r"))
    assert threads_points(repository, 120) == 12 * THREAD_POINTS
    assert threads_points(repository, 0) == 0
    with_threads = pipeline.points_for(repository, 120, 0, 0)
    assert with_threads >= 12 * THREAD_POINTS + 3
    repository.prs_synced_until = timezone.now()
    assert pipeline.points_for(repository, 125, 0, 120) == 4 + 1 * THREAD_POINTS, "5 changed"


def test_the_worker_counts_the_repositories_never_counted(user):  # noqa: F811
    """With shared tokens, once: the page Fetch then estimates from the database."""
    from community_insights.pipeline.worker import count_totals
    from tests.factories import AccessTokenFactory

    new = store_repository(repo("o/new"))
    secret = store_repository(repo("o/secret"))
    client = FakeClient(
        prs=[item(i, "a", "2026-01-01T00:00:00Z", reviews=[]) for i in range(7)],
        hidden={"o/secret"},
    )
    assert run(count_totals, lambda token: client) == 0, "without shared tokens, nothing"
    AccessTokenFactory(shared_percent=10)
    assert run(count_totals, lambda token: client) == 2
    new.refresh_from_db()
    secret.refresh_from_db()
    assert (new.prs_total, new.issues_total) == (7, 0)
    assert secret.prs_total is None and secret.totals_checked_at is not None, "not asked again"
    requests = client.requests
    assert run(count_totals, lambda token: client) == 0
    assert client.requests == requests
    (estimate,) = pipeline.stored_estimates([new])
    assert estimate.prs == 7 and estimate.points > 0


def test_a_failed_count_does_not_stop_the_worker(user, monkeypatch):  # noqa: F811
    """GitHub fails: the error is logged and the fetches go on."""
    import importlib

    from community_insights.pipeline import worker

    async def failing(make_client=None):
        """GitHub fails."""
        raise RuntimeError("GitHub is down")

    module = importlib.import_module("community_insights.pipeline.estimate")  # not the function
    monkeypatch.setattr(module, "count_unknown", failing)
    assert run(worker.count_totals) == 0
