"""How complete the data of repositories is and when it will be."""

from dataclasses import dataclass

from django.utils import timezone

from .. import data_stamp
from ..models import FetchJob, Repository
from .estimate import cached_counts

ITEMS_PER_SECOND = 20.0  # until measured


@dataclass
class Source:
    """A repository of a page with its items read and on GitHub.

    Attributes:
        repository: The repository.
        prs: Its pull requests read.
        issues: Its issues read.
        prs_total: Its pull requests on GitHub, None if not known.
        issues_total: Its issues on GitHub, None if not known.
    """

    repository: Repository
    prs: int
    issues: int
    prs_total: int | None
    issues_total: int | None

    @property
    def total(self) -> int | None:
        """Pull requests and issues on GitHub; None while unknown."""
        if self.prs_total is None or self.issues_total is None:
            return None
        return self.prs_total + self.issues_total

    @property
    def percent(self) -> int:
        """How much of the items is read, 0 to 100."""
        if self.total is None:
            read = self.repository.prs_synced_until and self.repository.issues_synced_until
            return 100 if read and not (self.prs or self.issues) else 0
        if self.total == 0:
            return 100
        return percent_of(self.prs + self.issues, self.total)


def percent_of(part: int, total: int) -> int:
    """How many percent the part is, rounded down: 100 only when nothing is missing.

    Args:
        part: The items read.
        total: All items.

    Returns:
        0 to 100.

    Examples:
        >>> percent_of(1968, 1971), percent_of(1971, 1971), percent_of(1, 1000)
        (99, 100, 0)
        >>> percent_of(5, 4), percent_of(0, 0)
        (100, 100)
    """
    if total <= 0:
        return 100
    return min(100, 100 * part // total)


def sources(repositories) -> list[Source]:
    """The sources of a page, with the items read of each.

    Args:
        repositories: The repositories.

    Returns:
        One source per repository.
    """
    cached = cached_counts(repositories)
    return [
        Source(
            r,
            cached.get(r.pk, {}).get("prs", 0),
            cached.get(r.pk, {}).get("issues", 0),
            r.prs_total,
            r.issues_total,
        )
        for r in repositories
    ]


def completeness(repositories) -> dict:
    """How complete the data of the repositories is.

    How complete the data of the repositories is, the active jobs and the estimated seconds
    until all is read.

    Args:
        repositories: The repositories.

    Returns:
        The percent, the items read and on GitHub, the active jobs, the seconds left and the
        sources.
    """
    found = kept_sources(repositories)
    have = sum(s.prs + s.issues for s in found)
    known = [s for s in found if s.total is not None]
    total = sum(s.total for s in found if s.total is not None)
    if not found:
        percent = 100
    elif len(known) < len(found):
        percent = sum(s.percent for s in found) // len(found)
    else:
        percent = percent_of(have, total)
    jobs = list(
        FetchJob.objects.filter(repository__in=repositories, status__in=FetchJob.ACTIVE)
        .select_related("repository")
        .order_by("-priority", "created")
    )
    return {
        "percent": percent,
        "items": have,
        "total": total if len(known) == len(found) else None,
        "sources": found,
        "jobs": jobs,
        "seconds_left": seconds_left(jobs),
    }


def kept_sources(repositories) -> list[Source]:
    """The sources of the repositories, kept until the data of one of them changes.

    Counting the items read is the slow part of a progress bar: a page with many of them,
    such as the start page with a card for each repository, counts them only after a change.
    The active jobs are not kept: they are read live.

    Args:
        repositories: The repositories.

    Returns:
        One source per repository, as ``sources`` returns them.
    """
    found = list(repositories)
    ids = sorted(r.pk for r in found)
    return data_stamp.kept("sources", [ids], lambda: sources(found), repositories=ids)


def items_per_second(jobs) -> float:
    """How fast items are read now, from a running job, else as measured before.

    Args:
        jobs: The active jobs.

    Returns:
        The items per second.
    """
    for job in jobs:
        if job.status == FetchJob.RUNNING and job.started and job.items_done >= 50:
            elapsed = (timezone.now() - job.started).total_seconds()
            if elapsed > 0:
                return job.items_done / elapsed
    return ITEMS_PER_SECOND


def seconds_left(jobs) -> float | None:
    """Until the active jobs are done; None without active jobs.

    Args:
        jobs: The active jobs.

    Returns:
        The seconds, or None.
    """
    if not jobs:
        return None
    rate = items_per_second(jobs)
    remaining = sum(max(0, j.items_expected - j.items_done) for j in jobs)
    wait = max(
        ((j.not_before - timezone.now()).total_seconds() for j in jobs if j.not_before),
        default=0,
    )
    return max(0.0, wait) + remaining / rate
