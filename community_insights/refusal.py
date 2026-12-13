"""The page that refuses a request of a crawler or of a visitor over a limit."""

from django.shortcuts import render

from .errors import CommunityError


def refuse(request, error: CommunityError, status: int, retry_after: int = 0, address: str = ""):
    """A page with the error, before any statistics are computed.

    Args:
        request: The request refused.
        error: Why: its title, what happened and the links to the documentation.
        status: The HTTP status, such as 403 or 429.
        retry_after: Seconds after which the visitor may try again; 0 for no ``Retry-After``.
        address: The address that was counted, "" to not show one.

    Returns:
        The page.
    """
    response = render(
        request,
        "community/refused.html",
        {"error": error, "address": address, "next": request.get_full_path()},
        status=status,
    )
    if retry_after:
        response["Retry-After"] = str(retry_after)
    return response
