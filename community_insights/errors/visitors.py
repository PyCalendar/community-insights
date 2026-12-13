"""Errors that keep crawlers and busy visitors from slowing the site down for everybody."""

from django.utils.translation import gettext_lazy as _

from .base import CommunityError


class CrawlerRefused(CommunityError):
    """A crawler asked for a page that robots.txt keeps crawlers away from.

    The pages of the statistics are computed on each request, so crawlers may
    read only what ``/robots.txt`` allows: the start page, Explore, About and the
    badges. A client whose user agent names a crawler (``CRAWLER_AGENTS``) gets
    this answer for the other pages. People who are signed in are never refused.
    If you are a person and see this, your browser sends the user agent of a
    crawler: sign in, or use another browser.

    What crawlers may read: :doc:`/how-to/use`.
    """

    title = _("Crawlers may not read this page")
    guide = "how-to/use.html#crawlers-and-limits"
    guide_title = _("Crawlers and limits")


class VisitorPagesLimitReached(CommunityError):
    """A visitor without an account opened too many pages from this address.

    Each page of the statistics is computed on request. Visitors who are not
    signed in may open some pages per address and minute and per hour
    (``VISITOR_PAGES_PER_MINUTE``, ``VISITOR_PAGES_PER_HOUR``), so that a
    program that reads the site does not slow it down for everybody. Wait a
    minute, or sign in: people with an account have no such limit.

    Crawlers and limits: :doc:`/how-to/use`.
    """

    title = _("Too many pages from this address")
    guide = "how-to/use.html#crawlers-and-limits"
    guide_title = _("Crawlers and limits")


class VisitorDownloadsLimitReached(CommunityError):
    """A visitor without an account downloaded too many tables from this address.

    Each download computes the table it contains, and a spreadsheet (ODS) is
    made in the background. Visitors who are not signed in may download some
    per address and hour (``VISITOR_DOWNLOADS_PER_HOUR``). Wait for the next
    hour, or sign in: people with an account have no such limit.

    Crawlers and limits: :doc:`/how-to/use`.
    """

    title = _("Too many downloads from this address")
    guide = "how-to/use.html#crawlers-and-limits"
    guide_title = _("Crawlers and limits")
