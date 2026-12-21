"""A stamp of the data: the same while the data is the same, new as soon as it changes.

django-cachalot notes for each table when it was last written, in the cache that all
processes share (gunicorn workers and the fetch worker). The stamp is made of these times,
so an image or a page drawn from the data can be kept and sent again, with an ETag, until a
table changes. It also holds the hour, because waiting times grow without any change of the
data, and the version of the site, because a new version draws differently.

What is drawn from some repositories has a stamp of them (``stamp(repositories)``): the
tables of the data of repositories (``OF_REPOSITORIES``) count by a note of each repository,
which a fetch sets when it stores something of it (``touch``). A fetch of one repository then
leaves what is kept of all others. The people and their places are in these tables, too: a
fetch sets the note of its repository, and the pages of other repositories of the same person
show a new name or place within the hour.
"""

import hashlib
import time
from collections.abc import Callable

from cachalot import api
from cachalot.cache import cachalot_caches
from cachalot.settings import cachalot_settings
from django.conf import settings
from django.core.cache import cache
from django.db import DEFAULT_DB_ALIAS

from . import version

HOUR = 3600
KEEP = 24 * 3600  # seconds a result stays in the cache; a new stamp leaves it unused
# tables that a fetch writes for its own bookkeeping, with every request to GitHub: the
# progress and sign of life of its job, the points left of its token. Nothing that is kept
# reads them, so they are not in the stamp; otherwise a running fetch throws away everything.
# Files made in the background (an ODS of the statistics) and the messages about them, too.
BOOKKEEPING = {
    "community_fetchjob",
    "community_accesstoken",
    "community_document",
    "community_message",
}
# the tables of the data of repositories: in a stamp of repositories, the notes of these
# repositories count for them (touch), not the notes of cachalot
OF_REPOSITORIES = {
    "community_repository",
    "community_item",
    "community_event",
    "community_commit",
    "community_itemcommit",
    "community_suggestion",
    "community_person",
    "community_location",
}
NOTE = "data-stamp:repository:{}"


def tables() -> list[str]:
    """The tables of the data the site shows: those of its models and their many-to-many.

    The tables of the bookkeeping of fetches (``BOOKKEEPING``) are left out.

    Returns:
        The names of the tables, sorted.
    """
    from .models import Item

    app = Item._meta.app_config
    assert app is not None
    found = {model._meta.db_table for model in app.get_models(include_auto_created=True)}
    return sorted(found - BOOKKEEPING)


def changed(table: str) -> float:
    """When the table was last written, as cachalot noted it.

    A table without a note (a new or cleared cache) gets one now: the stamp only moves on,
    and never back to a stamp that was already used for older data.

    Args:
        table: The name of the table.

    Returns:
        The time, in seconds since 1970.
    """
    return changes([table])[table]


def changes(names: list[str]) -> dict[str, float]:
    """When each table was last written, as cachalot noted it, read from the cache at once.

    A stamp is made for each card of a page: one request to the cache for all tables, not
    one per table (the cache is Redis, behind the network). Tables without a note get one
    now, as in ``changed``.

    Args:
        names: The names of the tables.

    Returns:
        The time of each table, in seconds since 1970.
    """
    store = cachalot_caches.get_cache()  # with what is noted in a transaction not committed
    keygen: Callable[[str, str], str] = cachalot_settings.CACHALOT_TABLE_KEYGEN  # pyright: ignore[reportAssignmentType]
    keys = {table: keygen(DEFAULT_DB_ALIAS, table) for table in names}
    found = store.get_many(list(keys.values()))
    missing = [table for table, key in keys.items() if not found.get(key)]
    if missing:
        api.invalidate(*missing, cache_alias=cachalot_settings.CACHALOT_CACHE)  # pyright: ignore[reportArgumentType]
        store = cachalot_caches.get_cache()
        found.update(store.get_many([keys[table] for table in missing]))
    return {table: float(found.get(key) or 0.0) for table, key in keys.items()}


def touch(*repositories: int) -> None:
    """Note that data of repositories changed now: their stamps change.

    Called after the change is committed, so that nobody keeps the data from before under
    the new stamp.

    Args:
        *repositories: The ids of the repositories.
    """
    if repositories:
        now = time.time()
        cache.set_many({NOTE.format(pk): now for pk in repositories}, None)


def noted(repository: int) -> float:
    """When the data of a repository last changed, as ``touch`` noted it.

    A repository without a note (a new or cleared cache) gets one now, as tables do
    (``changed``).

    Args:
        repository: The id of the repository.

    Returns:
        The time, in seconds since 1970.
    """
    return notes([repository])[repository]


def notes(repositories) -> dict[int, float]:
    """When the data of each repository last changed, read from the cache at once.

    Args:
        repositories: The ids of the repositories.

    Returns:
        The time of each repository, in seconds since 1970.
    """
    keys = {pk: NOTE.format(pk) for pk in repositories}
    found = cache.get_many(list(keys.values()))
    missing = [pk for pk, key in keys.items() if not found.get(key)]
    if missing:
        now = time.time()
        for pk in missing:
            cache.add(keys[pk], now, None)  # another process may have noted it meanwhile
        found.update(cache.get_many([keys[pk] for pk in missing]))
    return {pk: float(found.get(key) or 0.0) for pk, key in keys.items()}


def stamp(now: float | None = None, repositories=None) -> str | None:
    """The stamp of the data at this moment, of all of it or of some repositories.

    Args:
        now: The time in seconds since 1970; the current time if None.
        repositories: The ids of the repositories what is kept is drawn from; None for all
            the data.

    Returns:
        A hexadecimal hash, or None when cachalot is off, which notes no changes.

    Examples:
        >>> from django.test import override_settings
        >>> with override_settings(CACHALOT_ENABLED=False):
        ...     stamp() is None
        True
    """
    if not settings.CACHALOT_ENABLED:
        return None
    hour = int((time.time() if now is None else now) // HOUR)
    build = version.get()
    parts = [str(build.get(key, "")) for key in ("version", "commit_full", "built")]
    parts.append(str(hour))
    if repositories is None:
        parts += [f"{table}={when!r}" for table, when in changes(tables()).items()]
    else:
        shared = [table for table in tables() if table not in OF_REPOSITORIES]
        parts += [f"{table}={when!r}" for table, when in changes(shared).items()]
        noted_of = notes(sorted(set(repositories)))
        parts += [f"repository {pk}={when!r}" for pk, when in noted_of.items()]
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()


def kept[T](name: str, parts: list, compute: Callable[[], T], repositories=None) -> T:
    """What compute returns, kept in the cache until the data changes.

    Args:
        name: What is computed, such as ``contributors``.
        parts: Everything else it depends on, as texts or numbers.
        compute: Computes it; called when it is not kept.
        repositories: The ids of the repositories it is computed from: kept until the data
            of these changes; None for all the data.

    Returns:
        What compute returned, now or before with the same stamp.
    """
    found = stamp(repositories=None if repositories is None else list(repositories))
    if found is None:
        return compute()
    key = "kept:" + hashlib.sha256("\n".join([found, name, *map(str, parts)]).encode()).hexdigest()
    value = cache.get(key)
    if value is None:
        value = compute()
        cache.set(key, value, KEEP)
    return value
