"""Which cache the site uses by default, when ``CACHE_URL`` does not name one."""

from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

# entries of the file cache before it deletes some: Django's default, 300, is full after a few
# pages, as django-cachalot keeps the answers of the database there
FILE_CACHE_ENTRIES = 20000
# the database of Redis for the cache; django-waf and the limits use the one of REDIS_URL
REDIS_CACHE_DATABASE = 1


def default_cache_url(testing: bool, redis_url: str, data_dir: Path) -> str:
    """The address of the default cache: Redis if the site has it, else files.

    Redis drops the keys used least recently when it is full, so the notes of
    django-cachalot of when each table was written, which every page reads, stay. A full
    file cache deletes entries by chance, also these notes; then the stamp of the data
    changes and nothing stays kept.

    Args:
        testing: Whether the tests run: they keep the cache in memory.
        redis_url: The address of Redis, ``REDIS_URL``; "" without Redis.
        data_dir: The directory of the data, for the file cache.

    Returns:
        The address of the cache, for django-environ.

    Examples:
        >>> default_cache_url(False, "redis://redis:6379/0", Path("/data"))
        'redis://redis:6379/1'
        >>> default_cache_url(False, "", Path("/data"))
        'filecache:///data/cache'
        >>> default_cache_url(True, "redis://redis:6379/0", Path("/data"))
        'locmemcache://'
    """
    if testing:
        return "locmemcache://"
    if redis_url:
        parts = urlsplit(redis_url)
        return urlunsplit(parts._replace(path=f"/{REDIS_CACHE_DATABASE}"))
    return f"filecache://{data_dir / 'cache'}"
