"""How complete the data is, kept until the data of the repositories changes (kept_sources)."""

import importlib

import pytest
from django.core.cache import cache
from django.utils import timezone

from community_insights import pipeline
from community_insights.models import FetchJob, Item, Repository
from community_insights.pipeline.estimate import estimates_of
from community_insights.sync import store_repository
from community_insights.sync.store import changed
from tests.factories import FetchJobFactory

from ..fakes import repo

pytestmark = pytest.mark.django_db
# the package exports the function completeness under the name of its module
module = importlib.import_module("community_insights.pipeline.completeness")


@pytest.fixture(autouse=True)
def _empty_cache():
    """Each test starts with an empty cache."""
    cache.clear()


@pytest.fixture
def counted(monkeypatch):
    """The repositories whose sources were counted, one list per count."""
    calls = []
    compute = module.sources

    def counting(repositories):
        """Note the repositories, then count."""
        calls.append(sorted(r.full_name for r in repositories))
        return compute(repositories)

    monkeypatch.setattr(module, "sources", counting)
    return calls


def one(name: str):
    """The repositories of a card of one repository, as the start page asks for them."""
    return Repository.objects.filter(full_name=name)


def test_the_sources_are_counted_once_while_nothing_changes(counted):
    """A progress bar shown again does not count the items again."""
    store_repository(repo("o/a", 1))
    first = pipeline.completeness(one("o/a"))
    again = pipeline.completeness(one("o/a"))
    assert counted == [["o/a"]]
    assert (first["percent"], first["items"]) == (again["percent"], again["items"])


def test_a_write_of_the_repository_counts_again(counted):
    """Items stored by a fetch are in the next progress bar."""
    repository = store_repository(repo("o/a", 1))
    assert pipeline.completeness(one("o/a"))["items"] == 0
    now = timezone.now()
    Item.objects.create(
        repository=repository, kind=Item.PR, number=1, state="open", created_at=now, updated_at=now
    )
    changed(repository)  # as the store notes each write
    assert pipeline.completeness(one("o/a"))["items"] == 1
    assert counted == [["o/a"], ["o/a"]]


def test_a_fetch_of_another_repository_keeps_the_count(counted):
    """The start page has a card per repository: a fetch of one leaves the others kept."""
    store_repository(repo("o/a", 1))
    other = store_repository(repo("o/b", 2))
    pipeline.completeness(one("o/a"))
    changed(other)
    pipeline.completeness(one("o/a"))
    assert counted == [["o/a"]]


def test_the_jobs_are_read_live(counted):
    """A queued fetch shows at once, though the count is kept."""
    repository = store_repository(repo("o/a", 1))
    assert pipeline.completeness(one("o/a"))["jobs"] == []
    job = FetchJobFactory(repository=repository, status=FetchJob.QUEUED)
    assert pipeline.completeness(one("o/a"))["jobs"] == [job]
    assert counted == [["o/a"]]


def test_totals_asked_of_github_count_again(counted):
    """The totals of an estimate are stored: the percent of the progress bar uses them."""
    repository = store_repository(repo("o/a", 1))
    assert pipeline.completeness(one("o/a"))["total"] is None
    estimates_of(one("o/a"), {"o/a": (3, 4)}, asked={"o/a"})
    assert pipeline.completeness(one("o/a"))["total"] == 7
    assert counted == [["o/a"], ["o/a"]]
    repository.refresh_from_db()
    assert (repository.prs_total, repository.issues_total) == (3, 4)


def test_without_repositories_nothing_is_counted(counted):
    """No repositories: complete, and nothing to keep."""
    found = pipeline.completeness(Repository.objects.none())
    assert (found["percent"], found["sources"], found["jobs"]) == (100, [], [])
