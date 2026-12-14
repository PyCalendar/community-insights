"""The page that refuses a request of a bot or of a visitor over a limit.

django-slow-bot-visitors refuses before any view runs and calls :func:`respond` (its setting
``RESPOND``), so that the page shows the error of this site with the link to its documentation.
"""

from django.conf import settings
from django.shortcuts import render
from django.utils.translation import gettext

from . import errors


def error_of(refusal) -> errors.CommunityError:
    """The error of this site for a refusal of django-slow-bot-visitors.

    Args:
        refusal: The ``Refusal``: its kind, the rule or action, the rate and the address.

    Returns:
        The error, with what happened.

    Examples:
        >>> from django_slow_bot_visitors.refusal import Refusal
        >>> type(error_of(Refusal("crawler"))).__name__
        'CrawlerRefused'
        >>> type(error_of(Refusal("limit", name="downloads", rate="10/h"))).__name__
        'VisitorDownloadsLimitReached'
    """
    if refusal.kind == "crawler":
        return errors.CrawlerRefused()
    if refusal.kind == "blocked":
        return errors.VisitorBlocked()
    if refusal.kind == "action":
        return errors.VisitorLimitReached(
            gettext(
                "Visitors may do this %(times)s times per hour. "
                "Sign up to use your own tokens, or wait for the next hour."
            )
            % {"times": refusal.rate.partition("/")[0]}
        )
    if refusal.name == "downloads":
        return errors.VisitorDownloadsLimitReached(
            gettext(
                "Visitors may download %(times)s tables per hour. "
                "Sign in, or wait for the next hour."
            )
            % {"times": settings.VISITOR_DOWNLOADS_PER_HOUR}
        )
    if refusal.name.startswith("pages-"):
        return errors.VisitorPagesLimitReached(
            gettext(
                "Visitors may open %(minute)s pages per minute and %(hour)s per hour. "
                "Sign in, or wait a little."
            )
            % {"minute": settings.VISITOR_PAGES_PER_MINUTE, "hour": settings.VISITOR_PAGES_PER_HOUR}
        )
    return errors.VisitorRequestsLimitReached(
        gettext("Wait %(seconds)s seconds, or sign in.") % {"seconds": refusal.retry_after}
    )


def respond(request, refusal):
    """The page of a refused request, before any statistics are computed.

    The package adds ``Retry-After`` and ``Cache-Control: no-store``.

    Args:
        request: The request refused.
        refusal: Why: its kind, the rule, the seconds to wait and the counted address.

    Returns:
        The page, 403 for crawlers and blocks, 429 for limits.
    """
    return render(
        request,
        "community/refused.html",
        {
            "error": error_of(refusal),
            "address": refusal.address,
            "next": request.get_full_path(),
        },
        status=refusal.status,
    )
