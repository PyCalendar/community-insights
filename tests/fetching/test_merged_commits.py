"""The commits of merged branches are read, though they are older than the last fetch."""

from datetime import UTC, datetime, timedelta
from importlib import import_module

import pytest
from django.apps import apps

from community_insights.models import Item, ItemCommit, Repository
from community_insights.sync import store
from community_insights.sync.store import BRANCH_AGE, commits_window

pytestmark = pytest.mark.django_db
LAST_FETCH = datetime(2026, 12, 1, tzinfo=UTC)


def pull(repository, number, created, closed=None, merged=True) -> Item:
    """A pull request, merged or closed at ``closed``.

    Args:
        repository: Its repository.
        number: Its number.
        created: When it was opened.
        closed: When it was merged or closed, None if it is open.
        merged: Whether it was merged.

    Returns:
        The pull request.
    """
    return Item.objects.create(
        repository=repository,
        kind=Item.PR,
        number=number,
        author="bob",
        state="closed" if closed else "open",
        merged=merged and closed is not None,
        created_at=created,
        updated_at=closed or created,
        closed_at=closed,
    )


@pytest.fixture
def repository() -> Repository:
    """A repository whose commits were read up to ``LAST_FETCH``."""
    return Repository.objects.create(full_name="o/r", commits_synced_until=LAST_FETCH)


def test_a_repository_read_first_reads_all_commits():
    """Never read: all commits, and no merge to cover."""
    assert commits_window(Repository.objects.create(full_name="o/new")) == (None, None)


def test_without_merges_only_the_new_commits(repository):
    """No branch merged since the last fetch: only what is newer."""
    pull(repository, 1, LAST_FETCH - timedelta(days=90), LAST_FETCH - timedelta(days=1))
    pull(repository, 2, LAST_FETCH - timedelta(days=90))  # open
    pull(repository, 3, LAST_FETCH - timedelta(days=90), LAST_FETCH + timedelta(days=1), False)
    assert commits_window(repository) == (LAST_FETCH, None)


def test_a_merge_reads_from_before_its_branch(repository):
    """A branch merged since the last fetch: from before its pull request was opened."""
    created = LAST_FETCH - timedelta(days=60)
    merged = LAST_FETCH + timedelta(days=2)
    pull(repository, 1, created, merged)
    pull(repository, 2, LAST_FETCH - timedelta(days=10), LAST_FETCH + timedelta(days=1))
    assert commits_window(repository) == (created - BRANCH_AGE, merged)


def test_a_commit_older_than_its_pull_request(repository):
    """The first commit read of a branch can be older than its pull request."""
    item = pull(repository, 1, LAST_FETCH - timedelta(days=5), LAST_FETCH + timedelta(days=1))
    made = LAST_FETCH - timedelta(days=200)
    ItemCommit.objects.create(item=item, actor="bob", at=made)
    assert commits_window(repository)[0] == made - BRANCH_AGE


def test_the_pull_requests_of_other_repositories_do_not_count(repository):
    """Only the merges of the repository widen what is read."""
    other = Repository.objects.create(full_name="o/other")
    pull(other, 1, LAST_FETCH - timedelta(days=60), LAST_FETCH + timedelta(days=1))
    assert commits_window(repository) == (LAST_FETCH, None)


def test_the_merges_count_once(repository):
    """After the fetch, the mark is after the merge: it is not read again."""
    merged = LAST_FETCH + timedelta(days=1)
    pull(repository, 1, LAST_FETCH - timedelta(days=60), merged)
    store.finish_commits(repository, merged, None)
    assert commits_window(repository) == (merged, None)


def test_the_migration_reads_the_merges_since_commits_are_read_again(repository):
    """Fetched before: the next fetch reads the branches merged since commits are read."""
    migration = import_module("community_insights.migrations.0017_read_commits_of_merged_branches")
    early = Repository.objects.create(
        full_name="o/early", commits_synced_until=datetime(2026, 10, 1, tzinfo=UTC)
    )
    never = Repository.objects.create(full_name="o/never")
    migration.read_again(apps, None)
    for found, expected in [
        (repository, migration.COMMITS_READ_SINCE),
        (early, datetime(2026, 10, 1, tzinfo=UTC)),
        (never, None),
    ]:
        found.refresh_from_db()
        assert found.commits_synced_until == expected
