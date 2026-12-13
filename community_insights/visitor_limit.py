"""How often visitors without an account may add repositories and fetch: per address and hour.

Visitors use the tokens people donated to the site. A limit per address keeps one visitor from
using them all up. django-ratelimit counts; the address comes from ``client_address``, which
trusts only the proxies of ``TRUSTED_PROXIES``.
"""

from django.conf import settings
from django.utils.translation import gettext
from django_ratelimit.core import is_ratelimited

from .errors import VisitorLimitReached


def client_address(request, proxies: int | None = None) -> str:
    """The address of the visitor, behind the trusted proxies.

    Each proxy adds the address it was reached from to ``X-Forwarded-For``. With ``proxies``
    trusted proxies in front of Django (``TRUSTED_PROXIES``, 1 for the nginx of the container),
    the visitor is the address that the outermost one added. Addresses added before it can be
    made up by the visitor, so they are not used.

    Args:
        request: The request.
        proxies: How many proxies to trust, ``TRUSTED_PROXIES`` if None.

    Returns:
        The address.

    Examples:
        >>> from django.test import RequestFactory
        >>> request = RequestFactory().get("/", REMOTE_ADDR="127.0.0.1",
        ...                                HTTP_X_FORWARDED_FOR="6.6.6.6, 203.0.113.9")
        >>> client_address(request, 0), client_address(request, 1), client_address(request, 5)
        ('127.0.0.1', '203.0.113.9', '6.6.6.6')
    """
    trusted: int = settings.TRUSTED_PROXIES if proxies is None else proxies
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    chain = [part.strip() for part in forwarded.split(",") if part.strip()]
    chain.append(request.META.get("REMOTE_ADDR", ""))
    return chain[max(0, len(chain) - 1 - trusted)]


class VisitorLimit:
    """A number of actions per hour, or another period, for each address of visitors.

    Args:
        action: The name of the action, such as ``submit``.
        times: How many are allowed in the period; 0 for no limit.
        period: ``h`` for an hour, ``m`` for a minute.
    """

    def __init__(self, action: str, times: int, period: str = "h"):
        """Count actions of visitors per address and period.

        Args:
            action: The name of the action, such as ``submit``.
            times: How many are allowed in the period; 0 for no limit.
            period: ``h`` for an hour, ``m`` for a minute.
        """
        self.action = action
        self.times = times
        self.period = period

    def reached(self, request, address: str = "") -> bool:
        """Count an action of a visitor, and tell whether it is one too many.

        django-ratelimit counts in the cache, per action and address, in windows of the period.
        People with an account are not counted.

        Args:
            request: The request of the action.
            address: The address to count, ``client_address`` if "".

        Returns:
            True if the address did this too often in this period.
        """
        if self.times <= 0 or request.user.is_authenticated:
            return False
        key = address or client_address(request)
        return is_ratelimited(
            request,
            group=f"visitor-limit:{self.action}",
            key=lambda group, request: key,
            rate=f"{self.times}/{self.period}",
            increment=True,
        )

    def count(self, request) -> None:
        """Count an action of a visitor per hour; people with an account are not limited.

        Args:
            request: The request of the action.

        Raises:
            VisitorLimitReached: If the address did this too often in this hour.
        """
        if self.reached(request):
            raise VisitorLimitReached(
                gettext(
                    "Visitors may do this %(times)s times per hour. "
                    "Sign up to use your own tokens, or wait for the next hour."
                )
                % {"times": self.times}
            )
