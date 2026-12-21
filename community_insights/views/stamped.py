"""Images drawn from the data, kept until the data changes and sent again only if needed."""

import functools
import hashlib

from django.core.cache import cache
from django.http import HttpResponse, HttpResponseNotModified
from django.utils import timezone, translation
from django.utils.cache import add_never_cache_headers, patch_cache_control, patch_vary_headers
from django.utils.http import parse_etags

from .. import data_stamp


def key(request, view: str, stamp: str) -> str:
    """What the image depends on, as a hash: the data, the address, who asks and how.

    Args:
        request: The request: its address with the parameters, user, language, time zone.
        view: The name of the view.
        stamp: The stamp of the data (data_stamp.stamp).

    Returns:
        A hexadecimal hash.
    """
    parts = [
        stamp,
        view,
        request.get_full_path(),
        str(request.user.pk) if request.user.is_authenticated else "",
        translation.get_language() or "",
        timezone.get_current_timezone_name(),
    ]
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()


def repositories_of(request, kwargs) -> list[int] | None:
    """The repositories an image of the address is drawn from, before the view checks access.

    Only to choose the stamp: the view still checks who may see it. A public scope names
    repositories or owners, a scope of projects their numbers, a badge of a project its
    secret token.

    Args:
        request: The request, for the projects of the user (``all``).
        kwargs: The arguments of the address, such as ``scope`` or ``token``.

    Returns:
        The ids of the repositories, or None if they are not known: then the stamp of all
        the data.
    """
    from django.http import Http404

    from ..models import Project, Repository
    from .scope import PROJECTS, public_repositories

    if "token" in kwargs:
        projects = Project.objects.filter(badge_token=kwargs["token"])
    elif "scope" in kwargs:
        text = str(kwargs["scope"])
        if not PROJECTS.match(text):
            try:
                return sorted(public_repositories(text).values_list("pk", flat=True))
            except Http404:
                return None
        if not request.user.is_authenticated:
            return None
        projects = request.user.projects.all()
        if text != "all":
            projects = projects.filter(pk__in=[int(part) for part in text.split("-")])
    else:
        return None
    found = Repository.objects.filter(projects__in=projects).distinct()
    return sorted(found.values_list("pk", flat=True)) or None


def stamped(view):
    """Keep what the view answers until the data changes; answer with an ETag.

    A browser that has the image asks with ``If-None-Match`` and gets ``304 Not Modified``.
    Another one gets the image from the cache, without drawing it again. Only answers with
    the status 200 are kept. Without a stamp (cachalot off) the view answers every time.

    Args:
        view: A view that answers a GET with an image or data.

    Returns:
        The view, kept.
    """

    @functools.wraps(view)
    def wrapper(request, *args, **kwargs):
        stamp = data_stamp.stamp(repositories=repositories_of(request, kwargs))
        if stamp is None or request.method not in ("GET", "HEAD"):
            response = view(request, *args, **kwargs)
            add_never_cache_headers(response)
            return response
        found = key(request, view.__name__, stamp)
        etag = f'"{found}"'
        kept = cache.get(f"stamped:{found}")
        if kept is None:
            response = view(request, *args, **kwargs)
            if response.status_code != 200:
                add_never_cache_headers(response)
                return response
            kept = (
                response.content,
                response["Content-Type"],
                response.get("Cache-Control"),
                response.get("Access-Control-Allow-Origin"),
            )
            cache.set(f"stamped:{found}", kept, data_stamp.KEEP)
        content, content_type, cache_control, origin = kept
        if etag in parse_etags(request.headers.get("If-None-Match", "")):
            response = HttpResponseNotModified()
        else:
            response = HttpResponse(content, content_type=content_type)
        response["ETag"] = etag
        if origin:  # the JSON of a badge, read by other sites
            response["Access-Control-Allow-Origin"] = origin
        if cache_control:  # chosen by the view, such as the 15 minutes of a badge
            response["Cache-Control"] = cache_control
        else:  # the browser keeps it, but asks each time: 304 while the data is the same
            patch_cache_control(response, no_cache=True)
            if request.user.is_authenticated:
                patch_cache_control(response, private=True)
        patch_vary_headers(response, ("Cookie",))
        return response

    return wrapper
