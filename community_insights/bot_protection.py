"""How the protection against bots runs: with Redis, as on the live site, or without."""

from django.conf import settings

REDIS, UNREACHABLE, MEMORY = "redis", "redis-unreachable", "memory"


def state() -> str:
    """Whether the counts of the limits and django-waf use Redis, and whether it answers.

    Returns:
        ``redis`` when Redis answers (django-waf on unless ``DJANGO_WAF_ENABLED`` is false),
        ``redis-unreachable`` when ``REDIS_URL`` is set but Redis does not answer, which lets
        everybody through, and ``memory`` without ``REDIS_URL``.

    Examples:
        >>> state()  # the tests have no REDIS_URL
        'memory'
    """
    if not settings.REDIS_URL:
        return MEMORY
    from django_redis import get_redis_connection

    try:
        get_redis_connection("bots").ping()
    except Exception:  # any error of the connection: the protection lets everybody through
        return UNREACHABLE
    return REDIS
