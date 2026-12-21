"""Queue a fetch of what changed when a page or a badge is opened, without waiting for it.

A signed-in person on the page of replies queues a fetch of the repositories not fetched for
``AUTO_FETCH_AFTER_MINUTES``. Visitors who are not signed in and badges queue one only for the
repositories not fetched for ``AUTO_FETCH_STALE_HOURS``, a day by default. The requests that
come at the same time wait for one check (``SingleFlight``), which queues at most one fetch;
then all show what is in the database, and the progress bar follows the fetch. Only the worker
reads GitHub: no page waits for it. Without points left in the tokens they may use, nothing is
queued. There is no refresh on a schedule: only what is looked at is fetched.
"""

from datetime import datetime, timedelta
from types import SimpleNamespace

from django.conf import settings
from django.utils import timezone

from ..models import FetchJob
from .estimate import Estimate
from .jobs import enqueue
from .single_flight import SingleFlight


def unasked(token: str) -> SimpleNamespace:
    """A client that is never asked: the points left come from what this site counted.

    Each token gets its own, as a token entry writes its limits into its client.

    Args:
        token: The token, not used.

    Returns:
        The client, with an unknown rate.
    """
    return SimpleNamespace(rate=SimpleNamespace(remaining=None, reset_at=None))


def outdated(repositories, now: datetime, minutes: float | None = None) -> list:
    """The repositories to fetch again: read before, but not for a while.

    A repository that was never read needs the page Fetch, with its estimate; one with a
    job that waits or runs, or one of the last ``AUTO_FETCH_AFTER_MINUTES`` (also a failed
    one), is not queued again.

    Args:
        repositories: The repositories.
        now: The time now.
        minutes: How long ago they were read at least; ``AUTO_FETCH_AFTER_MINUTES`` if None.

    Returns:
        The repositories.
    """
    age: float = settings.AUTO_FETCH_AFTER_MINUTES if minutes is None else minutes
    after = now - timedelta(minutes=age)
    retry = now - timedelta(minutes=settings.AUTO_FETCH_AFTER_MINUTES)
    jobs = FetchJob.objects.filter(repository__in=repositories)
    recent = set(
        jobs.filter(created__gte=min(after, retry)).values_list("repository", flat=True)
    ) | set(jobs.filter(status__in=FetchJob.ACTIVE).values_list("repository", flat=True))
    return [
        r
        for r in repositories
        if r.fetched_at is not None and r.fetched_at < after and r.pk not in recent
    ]


def has_points(user, now: datetime, use=None) -> bool:
    """Whether the tokens a fetch of the user would use have points left in this hour.

    Args:
        user: Whose tokens; None for the tokens shared on this site.
        now: The time now.
        use: The public use of the fetch (``tokens.Use``), whose grants count too.

    Returns:
        True if a token has points left or no limit.
    """
    from ..tokens.access import entries_for, points_left

    entries = entries_for(user, make_client=unasked, use=use)
    if not entries:
        return False
    left = points_left(entries, now)
    return left["unlimited"] or left["total"] > 0


def refresh(
    repositories, user, person, reason: str, reason_url: str = "", use=None, flight=None
) -> bool:
    """Queue a fetch of the repositories that may have changed, without waiting for it.

    Args:
        repositories: The repositories of the page.
        user: Whose tokens read: the person who shares the page; None for the shared ones.
        person: Who opens the page: signed in, after ``AUTO_FETCH_AFTER_MINUTES``; else, and
            for badges, after ``AUTO_FETCH_STALE_HOURS``.
        reason: Why, shown on the page Downloads.
        reason_url: The page that asked.
        use: The public use (``tokens.Use``): the grants of tokens for it may read too.
        flight: Runs the check once for the requests at the same time; ``SingleFlight()`` if
            None.

    Returns:
        True if a fetch was queued, here or by a request at the same time.
    """
    if person.is_authenticated:
        minutes = settings.AUTO_FETCH_AFTER_MINUTES
    else:
        minutes = settings.AUTO_FETCH_STALE_HOURS * 60
    repositories = list(repositories)
    if minutes <= 0 or not repositories:
        return False

    def check() -> bool:
        now = timezone.now()
        found = outdated(repositories, now, minutes)
        if not found or not has_points(user, now, use):
            return False
        return bool(
            enqueue(
                user,
                [Estimate(repository=r, prs=None, issues=None, cached=0, points=1) for r in found],
                reason=reason,
                reason_url=reason_url,
                use=use,
            )
        )

    key = ",".join(str(r.pk) for r in sorted(repositories, key=lambda r: r.pk))
    return (flight or SingleFlight()).run(f"refresh:{minutes}:{key}", check)
