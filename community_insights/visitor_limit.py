"""How often visitors without an account may add repositories and fetch: per address and hour.

Visitors use the tokens people donated to the site. A limit per address keeps one visitor from
using them all up. django-slow-bot-visitors counts (``ActionLimit``), with the address behind
the trusted proxies (``DJANGO_WAF_TRUSTED_PROXIES``).
"""

from django_slow_bot_visitors.action_limit import ActionLimit
from django_slow_bot_visitors.errors import LimitReached

from .refusal import error_of


class VisitorLimit:
    """A number of actions per hour for each address of visitors without an account.

    Args:
        action: The name of the action, such as ``submit``.
        times: How many are allowed per hour; 0 for no limit.
    """

    def __init__(self, action: str, times: int):
        """Count actions of visitors per address and hour.

        Args:
            action: The name of the action, such as ``submit``.
            times: How many are allowed per hour; 0 for no limit.
        """
        self.action = action
        self.times = times

    def count(self, request) -> None:
        """Count an action of a visitor; people with an account are not limited.

        Args:
            request: The request of the action.

        Raises:
            VisitorLimitReached: If the address did this too often in this hour.
        """
        if self.times <= 0:
            return
        try:
            ActionLimit(self.action, f"{self.times}/h").count(request)
        except LimitReached as reached:
            raise error_of(reached.refusal) from reached
