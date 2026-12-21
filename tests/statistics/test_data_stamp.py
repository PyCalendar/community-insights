"""The stamp of the data and the results kept with it (data_stamp.py)."""

import pytest
from cachalot import api
from django.core.cache import cache
from django.utils import timezone

from community_insights import data_stamp
from community_insights.models import Person, Repository
from community_insights.models.cached import TOUCH_EVERY

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _empty_cache():
    """Each test starts with an empty cache."""
    cache.clear()


def test_the_tables_of_the_data():
    """The stamp watches the tables of the site, also those of many-to-many fields."""
    tables = data_stamp.tables()
    for table in ("community_item", "community_event", "community_project_repositories"):
        assert table in tables
    assert "django_session" not in tables, "signing in does not change the data"
    assert "community_fetchjob" not in tables, "the progress of a fetch is no data shown"
    assert "community_accesstoken" not in tables, "the points left of a token are no data shown"


def test_the_stamp_stays_while_nothing_changes():
    """Reading gives the same stamp."""
    assert data_stamp.stamp(now=0) == data_stamp.stamp(now=0)
    Person.objects.count()
    assert data_stamp.stamp(now=0) == data_stamp.stamp(now=0)


def test_a_write_gives_a_new_stamp():
    """A write of a table gives a new stamp."""
    before = data_stamp.stamp(now=0)
    Person.objects.create(login="bob")
    assert data_stamp.stamp(now=0) != before


def test_the_hour_is_in_the_stamp():
    """Another hour, another stamp; the same hour, the same."""
    assert data_stamp.stamp(now=0) == data_stamp.stamp(now=data_stamp.HOUR - 1)
    assert data_stamp.stamp(now=0) != data_stamp.stamp(now=data_stamp.HOUR)


def test_a_forgotten_note_never_gives_an_older_stamp():
    """A cleared cache does not bring back the stamp of older data: the note is made now."""
    first = data_stamp.changed("community_person")
    cache.clear()
    again = data_stamp.changed("community_person")
    assert again >= first > 0
    assert data_stamp.changed("community_person") == again, "and then it stays"


def test_the_version_is_in_the_stamp(monkeypatch):
    """A new version of the site draws differently: another stamp."""
    before = data_stamp.stamp(now=0)
    monkeypatch.setattr(data_stamp.version, "get", lambda: {"version": "9.9.9"})
    assert data_stamp.stamp(now=0) != before


def test_kept_computes_once_per_stamp():
    """kept computes once, until the data changes."""
    computed = []

    def compute():
        """Count the computations."""
        computed.append(1)
        return [len(computed)]

    assert data_stamp.kept("test", ["a"], compute) == [1]
    assert data_stamp.kept("test", ["a"], compute) == [1]
    assert data_stamp.kept("test", ["b"], compute) == [2], "other parts, another result"
    api.invalidate("community_item")
    assert data_stamp.kept("test", ["a"], compute) == [3], "the data changed"


def test_kept_computes_each_time_without_cachalot(settings):
    """Without cachalot nothing notes the changes: computed each time."""
    settings.CACHALOT_ENABLED = False
    computed = []
    data_stamp.kept("test", [], lambda: computed.append(1))
    data_stamp.kept("test", [], lambda: computed.append(1))
    assert len(computed) == 2


def test_touch_writes_only_after_an_hour():
    """Using a repository writes the table at most once an hour."""
    repository = Repository.objects.create(full_name="o/r", owner_login="o")
    assert Repository.touch_all(Repository.objects.all()) == 0, "just created"
    before = data_stamp.changed("community_repository")
    Repository.touch_all(Repository.objects.all())
    assert data_stamp.changed("community_repository") == before, "no write"
    old = timezone.now() - TOUCH_EVERY - timezone.timedelta(minutes=1)
    Repository.objects.filter(pk=repository.pk).update(last_used_at=old)
    assert Repository.touch_all(Repository.objects.all()) == 1
    repository.refresh_from_db()
    assert repository.last_used_at > old


def test_touch_of_one_object():
    """touch of one object writes it after an hour."""
    person = Person.objects.create(login="bob")
    Person.objects.filter(pk=person.pk).update(last_used_at=timezone.now() - 2 * TOUCH_EVERY)
    person.touch()
    person.refresh_from_db()
    assert timezone.now() - person.last_used_at < TOUCH_EVERY


def test_the_orders_of_the_page_of_replies_compute_the_replies_once(replied, client, monkeypatch):
    """Crawlers walk all the orders of the table: the replies are computed once per stamp."""
    from community_insights import stats

    calls = []
    compute = stats.pull_replies

    def counted(*args, **kwargs):
        """Count, then compute."""
        calls.append(kwargs.get("login"))
        return compute(*args, **kwargs)

    monkeypatch.setattr(stats, "pull_replies", counted)
    for order in ("person badge", "badge person", "open closed merged"):
        assert client.get("/s/o~r/replies/", {"order": order}).status_code == 200
    assert calls == [None]
    client.get("/s/o~r/replies/cid/")
    client.get("/s/o~r/replies/cid/", {"last": "30"})
    assert calls == [None, "cid", "cid"], "another person or time range is computed"


def test_the_cards_of_explore_are_computed_once_per_stamp(replied, client, monkeypatch):
    """The start page is Explore: its cards read all items, once per stamp, not per visit."""
    from community_insights.views import dashboard

    calls = []
    compute = dashboard.card_numbers

    def counted(user, repositories):
        """Count, then compute."""
        calls.append(sorted(repositories.values_list("full_name", flat=True)))
        return compute(user, repositories)

    monkeypatch.setattr(dashboard, "card_numbers", counted)
    for _ in range(3):
        assert client.get("/").status_code == 200
    assert calls == [["o/r"]]
    client.get("/explore/")
    assert calls == [["o/r"]], "Explore and the start page share the cards"
    from community_insights.sync import store_repository
    from tests.fakes import repo

    store_repository(repo("o/r", 7))  # as a fetch stores it
    client.get("/explore/")
    assert calls == [["o/r"], ["o/r"]], "a change of the data computes them again"


def test_signed_in_people_keep_cards_of_their_own(replied, client, monkeypatch):
    """The classes of people belong to a user: a person's cards are not those of visitors."""
    from community_insights.views import dashboard

    calls = []
    compute = dashboard.card_numbers

    def counted(user, repositories):
        """Count, then compute."""
        calls.append(user.is_authenticated)
        return compute(user, repositories)

    monkeypatch.setattr(dashboard, "card_numbers", counted)
    client.get("/explore/")
    client.force_login(replied["user"])
    client.get("/explore/")
    client.get("/explore/")
    assert calls == [False, True]


def test_an_idle_worker_keeps_the_stamp():
    """The worker looks for left jobs every minute: with none, it writes nothing.

    An UPDATE that changes no row still writes the table for cachalot; before 0.12.2 the
    stamp changed every minute, and nothing that was kept lived longer than that.
    """
    from community_insights import pipeline
    from community_insights.pipeline import worker

    first = data_stamp.stamp()
    assert pipeline.requeue_stale() == 0
    assert worker.work(once=True) == 0
    assert data_stamp.stamp() == first


def test_a_left_job_is_queued_again_and_keeps_the_stamp(replied):
    """A job left running goes back to the queue; the jobs are not in the stamp."""
    from datetime import timedelta

    from community_insights import pipeline
    from community_insights.models import FetchJob

    job = FetchJob.objects.create(
        repository=replied["repository"],
        status=FetchJob.RUNNING,
        started=timezone.now() - timedelta(hours=1),
    )
    first = data_stamp.stamp()
    assert pipeline.requeue_stale() == 1
    job.refresh_from_db()
    assert job.status == FetchJob.QUEUED
    assert data_stamp.stamp() == first, "the jobs are bookkeeping, not data"


def test_a_running_fetch_keeps_the_stamp_until_it_stores_data(replied):
    """The sign of life of a job and the points of a token change with every request to GitHub.

    The kept charts and pages stay; the data a fetch stores changes the stamp.
    """
    from community_insights.models import FetchJob, Item

    job = FetchJob.objects.create(repository=replied["repository"], status=FetchJob.RUNNING)
    first = data_stamp.stamp()
    job.beat = timezone.now()
    job.points_used = 3
    job.save()
    assert data_stamp.stamp() == first
    Item.objects.filter(repository=replied["repository"]).update(title="changed")
    assert data_stamp.stamp() != first


def test_a_stamp_of_repositories_changes_with_their_notes_only():
    """touch notes a repository: its stamps change, those of other repositories stay."""
    first = data_stamp.stamp(repositories=[1, 2])
    assert data_stamp.stamp(repositories=[2, 1, 1]) == first, "the order and twice do not count"
    data_stamp.touch(3)
    assert data_stamp.stamp(repositories=[1, 2]) == first
    data_stamp.touch(2)
    assert data_stamp.stamp(repositories=[1, 2]) != first
    assert data_stamp.stamp(repositories=[1]) != data_stamp.stamp(repositories=[1, 2])


def test_writes_of_data_of_repositories_leave_the_stamps_of_repositories():
    """Only the notes count for the tables of the data of repositories; the stamp of all of
    the data still changes with every write."""
    repository = Repository.objects.create(full_name="o/r", owner_login="o")
    of_one = data_stamp.stamp(repositories=[repository.pk])
    of_all = data_stamp.stamp()
    Person.objects.create(login="someone")
    Repository.objects.filter(pk=repository.pk).update(stars=3)
    assert data_stamp.stamp(repositories=[repository.pk]) == of_one
    assert data_stamp.stamp() != of_all


def test_a_lost_note_moves_the_stamp_on():
    """A repository without a note (a cleared cache) gets one now, never an old stamp."""
    first = data_stamp.stamp(repositories=[5])
    cache.delete(data_stamp.NOTE.format(5))
    assert data_stamp.stamp(repositories=[5]) != first


def test_the_tables_of_repositories_are_tables_of_the_site():
    """A renamed model would leave a table out of every stamp: they must exist."""
    assert data_stamp.OF_REPOSITORIES <= set(data_stamp.tables())


def test_a_stamp_reads_the_cache_twice(monkeypatch):
    """The start page makes a stamp per card: one request to Redis for the notes of all tables,
    one for those of all repositories, and none per table or repository."""
    from django.core.cache import caches

    data_stamp.stamp(repositories=[1, 2, 3])  # notes everything that has no note yet
    calls = []
    inside = []  # the cache of the tests reads many keys with a get for each: not counted

    for name in ("get", "get_many", "add", "has_key"):
        original = getattr(caches["default"], name)

        def counted(*args, _name=name, _original=original, **kwargs):
            """Note the call to the cache, then do it."""
            if not inside:
                calls.append(_name)
            inside.append(_name)
            try:
                return _original(*args, **kwargs)
            finally:
                inside.pop()

        monkeypatch.setattr(caches["default"], name, counted)
    first = data_stamp.stamp(repositories=[1, 2, 3])
    # the notes of the tables written in the transaction of the test are in cachalot's own
    # cache of the transaction: then only the notes of the repositories reach the cache
    assert calls in (["get_many"], ["get_many", "get_many"])
    assert data_stamp.stamp(repositories=[3, 2, 1]) == first


def test_lost_notes_of_several_repositories_move_the_stamp_on():
    """Notes deleted from the cache come back newer, all of them, in one stamp."""
    first = data_stamp.stamp(repositories=[1, 2])
    before = data_stamp.notes([1, 2])
    cache.delete_many([data_stamp.NOTE.format(1), data_stamp.NOTE.format(2)])
    after = data_stamp.notes([1, 2])
    assert after[1] >= before[1] and after[2] >= before[2]
    assert data_stamp.notes([1, 2]) == after, "and then they stay"
    assert data_stamp.stamp(repositories=[1, 2]) != first or after == before
