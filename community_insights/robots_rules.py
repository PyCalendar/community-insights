"""The rules of ``static/robots.txt``, for the crawlers that do not read them."""

from functools import cache
from pathlib import Path
from urllib.robotparser import RobotFileParser

from django.conf import settings


class RobotsRules:
    """Which pages robots.txt keeps crawlers away from, read with ``urllib.robotparser``.

    Args:
        text: The text of robots.txt.

    Examples:
        >>> rules = RobotsRules(chr(10).join(["User-agent: *", "Disallow: /s/"]))
        >>> rules.forbids("/s/plone~volto/"), rules.forbids("/about/")
        (True, False)
    """

    def __init__(self, text: str):
        """Read the rules.

        Args:
            text: The text of robots.txt.
        """
        self.parser = RobotFileParser()
        self.parser.parse(text.splitlines())

    def forbids(self, path: str, agent: str = "*") -> bool:
        """Whether a crawler may not read a page.

        Args:
            path: The path of the page, with its query.
            agent: The user agent of the crawler.

        Returns:
            True if robots.txt keeps it away.
        """
        return not self.parser.can_fetch(agent, path)

    @staticmethod
    @cache
    def of_site() -> "RobotsRules":
        """The rules of the site, read once from ``static/robots.txt``.

        Returns:
            The rules.
        """
        path = Path(settings.BASE_DIR) / "static" / "robots.txt"
        return RobotsRules(path.read_text(encoding="utf-8"))
