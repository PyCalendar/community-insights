"""The default cache: one that keeps the notes of django-cachalot, so the stamp stays.

On 2026-12-21 the start page took 4 to 22 seconds on each visit and the service was seen
down: the file cache, full after 300 entries, deleted a third of them by chance, also the
notes of when each table was written. The stamp of the data changed with each page, and
nothing that is kept until the data changes stayed kept.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from django.core.cache.backends.filebased import FileBasedCache

from community_insights.cache_url import FILE_CACHE_ENTRIES, default_cache_url

ROOT = Path(__file__).parents[2]


def caches_of(**environment) -> dict:
    """The caches the settings make, in a process of their own.

    Args:
        **environment: Variables of the environment, such as ``REDIS_URL``.

    Returns:
        The setting CACHES.
    """
    env = {k: v for k, v in os.environ.items() if k != "CACHE_URL"}
    env.update({"PRODUCTION": "false", "DEBUG": "", **environment})
    code = (
        "import json, django; django.setup(); from django.conf import settings; "
        "print(json.dumps(settings.CACHES))"
    )
    done = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        env={**env, "DJANGO_SETTINGS_MODULE": "community_insights.settings"},
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.splitlines()[-1])


def test_with_redis_the_cache_is_in_redis_beside_django_waf():
    """The site has Redis: the cache uses another database of it than django-waf."""
    caches = caches_of(REDIS_URL="redis://redis:6379/0")
    assert caches["default"]["BACKEND"] == "django_redis.cache.RedisCache"
    assert caches["default"]["LOCATION"] == "redis://redis:6379/1"
    assert caches["default"]["OPTIONS"]["IGNORE_EXCEPTIONS"], "a lost Redis is no error page"
    assert caches["bots"]["LOCATION"] == "redis://redis:6379/0"


def test_without_redis_the_file_cache_holds_many_entries(tmp_path):
    """Without Redis the cache is in files, and not full after a few pages."""
    caches = caches_of(REDIS_URL="", DATA_DIR=str(tmp_path))
    assert caches["default"]["BACKEND"].endswith("FileBasedCache")
    assert caches["default"]["LOCATION"] == str(tmp_path / "cache")
    assert caches["default"]["OPTIONS"]["MAX_ENTRIES"] == FILE_CACHE_ENTRIES


def test_cache_url_names_the_cache():
    """CACHE_URL wins over the default."""
    caches = caches_of(REDIS_URL="redis://redis:6379/0", CACHE_URL="locmemcache://")
    assert caches["default"]["BACKEND"].endswith("LocMemCache")


@pytest.mark.parametrize(
    ("redis_url", "expected"),
    [
        ("redis://redis:6379/0", "redis://redis:6379/1"),
        ("redis://redis:6379", "redis://redis:6379/1"),
        ("redis://:secret@redis.example:6380/3", "redis://:secret@redis.example:6380/1"),
    ],
)
def test_the_database_of_the_cache_in_redis(redis_url, expected):
    """Only the database changes: the host, the port and the password stay."""
    assert default_cache_url(False, redis_url, Path("/data")) == expected


def test_a_full_file_cache_loses_the_notes(tmp_path):
    """The fault: a file cache of 300 entries deletes a note among the answers; ours keeps it."""

    def kept_after_filling(entries: int) -> bool:
        """Note when a table was written, then keep the answers of a few pages.

        Args:
            entries: The entries of the cache before it deletes some.

        Returns:
            Whether the note is still there.
        """
        cache = FileBasedCache(str(tmp_path / str(entries)), {"OPTIONS": {"MAX_ENTRIES": entries}})
        cache.set("note", 1.0)
        for number in range(2000):  # about 17 culls: a note is kept by (2/3)**17
            cache.set(f"answer-{number}", number)
        return cache.get("note") is not None

    lost = sum(not kept_after_filling(300 + n) for n in range(3))  # deleted by chance
    assert lost, "Django's default deletes notes, the fault of 2026-12-21"
    assert kept_after_filling(FILE_CACHE_ENTRIES)
