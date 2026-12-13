"""Crawlers may read only what robots.txt allows, even those that do not read it."""

import re

from django.conf import settings

from .errors import CrawlerRefused
from .refusal import refuse
from .robots_rules import RobotsRules


def is_crawler(agent: str) -> bool:
    """Whether a user agent names a crawler that is not the link preview of a chat.

    Args:
        agent: The user agent.

    Returns:
        True for crawlers, ``CRAWLER_AGENTS`` but not ``LINK_PREVIEW_AGENTS``.

    Examples:
        >>> is_crawler("meta-webindexer/1.1 (+https://developers.facebook.com/docs/sharing/webmasters/crawler)")
        True
        >>> is_crawler("Slackbot-LinkExpanding 1.0 (+https://api.slack.com/robots)")
        False
        >>> is_crawler("Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0")
        False
    """
    crawlers, previews = settings.CRAWLER_AGENTS, settings.LINK_PREVIEW_AGENTS
    if not agent or not crawlers or not re.search(crawlers, agent, re.IGNORECASE):
        return False
    return not (previews and re.search(previews, agent, re.IGNORECASE))


class CrawlerGuard:
    """Middleware: a crawler gets 403 for the pages robots.txt keeps crawlers away from.

    Crawlers such as meta-webindexer read the statistics although robots.txt forbids them, and
    each page is computed on request. The guard refuses them before any view runs. People who
    are signed in are never refused.

    Args:
        get_response: The next step of the request.
    """

    def __init__(self, get_response):
        """Guard the views.

        Args:
            get_response: The next step of the request.
        """
        self.get_response = get_response

    def __call__(self, request):
        """Refuse a crawler on a page that robots.txt forbids.

        Args:
            request: The request.

        Returns:
            The page; for such a crawler the page of ``CrawlerRefused`` with 403.
        """
        agent = request.headers.get("User-Agent", "")
        if (
            is_crawler(agent)
            and RobotsRules.of_site().forbids(request.get_full_path(), agent)
            and not request.user.is_authenticated
        ):
            return refuse(request, CrawlerRefused(), 403)
        return self.get_response(request)
