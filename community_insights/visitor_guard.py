"""Visitors without an account may open some pages and downloads per address."""

import ipaddress
import logging
import re

from django.conf import settings
from django.utils.translation import gettext

from .errors import VisitorDownloadsLimitReached, VisitorPagesLimitReached
from .refusal import refuse
from .visitor_limit import VisitorLimit, client_address

log = logging.getLogger(__name__)

# not counted: files, badges and charts, which pages embed, polls of progress, and the pages to
# sign in, so that a visitor over the limit can sign in
FREE = re.compile(
    r"^/(static/|badge/|health/|robots\.txt$|favicon\.ico$|jsi18n/|i18n/|tz_detect/|accounts/"
    r"|admin/|documents/\d+/progress\.json$)"
    r"|^/s/[^/]+/(chart/|progress\.json$)"
)
# the downloads of tables, computed on request or made in the background
DOWNLOAD = re.compile(r"^/s/[^/]+/(data/[^/]+|contributors\.[a-z]+)$")
# the networks of the proxies in front of the site: their addresses are not those of visitors
INTERNAL = [
    ipaddress.ip_network(network)
    for network in (
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "127.0.0.0/8",
        "169.254.0.0/16",
        "::1/128",
        "fc00::/7",
        "fe80::/10",
    )
]


def is_internal(address: str) -> bool:
    """Whether an address is of a private network, such as a proxy, not of a visitor.

    Args:
        address: The address.

    Returns:
        True for private, loopback and link-local networks, and for what is no address.

    Examples:
        >>> is_internal("172.20.0.5"), is_internal("127.0.0.1"), is_internal("203.0.113.9")
        (True, True, False)
        >>> is_internal("2a03:2880::1"), is_internal("")
        (False, True)
    """
    try:
        found = ipaddress.ip_address(address)
    except ValueError:
        return True
    return any(found in network for network in INTERNAL if network.version == found.version)


class VisitorGuard:
    """Middleware: visitors without an account open some pages and downloads per address.

    Each page of the statistics is computed on request. Programs that read the site from one
    address would slow it down for everybody, so a visitor who is not signed in may open
    ``VISITOR_PAGES_PER_MINUTE`` and ``VISITOR_PAGES_PER_HOUR`` pages, and download
    ``VISITOR_DOWNLOADS_PER_HOUR`` tables; then the guard answers 429 before any view runs.
    django-ratelimit counts (``VisitorLimit``). An address of a private network is not counted:
    it is that of a proxy, when the proxies do not name the visitor, and counting it would limit
    all visitors together.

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
        """Count a page or download of a visitor; refuse it over a limit.

        Args:
            request: The request.

        Returns:
            The page; over a limit the page of the error with 429 and ``Retry-After``.
        """
        refused = self.refusal(request)
        return refused or self.get_response(request)

    def refusal(self, request):
        """The answer to a visitor over a limit, None to go on.

        Args:
            request: The request.

        Returns:
            The page of the error, or None.
        """
        if FREE.match(request.path) or request.user.is_authenticated:
            return None
        address = client_address(request)
        if is_internal(address):
            return None
        # every limit counts, so that a program that goes on stays refused
        minute = VisitorLimit("pages-minute", settings.VISITOR_PAGES_PER_MINUTE, "m")
        hour = VisitorLimit("pages-hour", settings.VISITOR_PAGES_PER_HOUR, "h")
        over_minute = minute.reached(request, address)
        over_hour = hour.reached(request, address)
        if DOWNLOAD.match(request.path):
            downloads = VisitorLimit("downloads", settings.VISITOR_DOWNLOADS_PER_HOUR, "h")
            if downloads.reached(request, address):
                log.info("visitor %s: too many downloads", address)
                error = VisitorDownloadsLimitReached(
                    gettext(
                        "Visitors may download %(times)s tables per hour. "
                        "Sign in, or wait for the next hour."
                    )
                    % {"times": downloads.times}
                )
                return refuse(request, error, 429, 3600, address)
        if over_minute or over_hour:
            log.info("visitor %s: too many pages", address)
            error = VisitorPagesLimitReached(
                gettext(
                    "Visitors may open %(minute)s pages per minute and %(hour)s per hour. "
                    "Sign in, or wait a little."
                )
                % {"minute": minute.times, "hour": hour.times}
            )
            return refuse(request, error, 429, 3600 if over_hour else 60, address)
        return None
