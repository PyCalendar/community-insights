"""The code suggestions of a pull request and whether they were applied, from its review threads.

A suggestion is a review comment with a block of suggested code (```` ```suggestion ````).
Its status, by the first rule that holds:

applied
    The author of the pull request took it up:

    1. **Committed from GitHub**: the author used **Commit suggestion** or **Add suggestion
       to batch**. A later commit is named "Apply suggestion(s) ...", has the suggester as an
       author or co-author, and the lines of the suggestion changed since (GitHub marks the
       comment outdated).
    2. **Changed by the author**: a later commit of the author of the pull request changed
       the lines the suggestion was made on (the comment is outdated).
    3. **The author replied**: the author of the pull request wrote a later comment in the
       thread.
unknown
    None of these, but the thread was resolved, or the suggestion was answered with another
    suggestion: it may have been applied by hand, or turned down.
open
    Anything else: the suggestion is not taken up yet.
"""

import re
from datetime import datetime

from django.utils.dateparse import parse_datetime

APPLIED, OPEN, UNKNOWN = "applied", "open", "unknown"
STATUSES = (UNKNOWN, OPEN, APPLIED)  # the order of the pages: what needs a look first
SUGGESTION = re.compile(r"^\s*```+\s*suggestion\b", re.MULTILINE)
# the commits GitHub makes for "Commit suggestion" and "Add suggestion to batch"
APPLY = re.compile(r"^apply (suggestions? from|suggestions? from code review)", re.IGNORECASE)


def is_suggestion(body: str) -> bool:
    r"""Whether a comment suggests code: it has a block ```` ```suggestion ````.

    Args:
        body: The text of the comment, in Markdown.

    Returns:
        True for a suggestion.

    Examples:
        >>> is_suggestion("Better:\n```suggestion\nx = 1\n```"), is_suggestion("```python")
        (True, False)
    """
    return bool(SUGGESTION.search(body or ""))


def login_of(node: dict | None) -> str:
    """The login of the author of a node, "" for a deleted account.

    Args:
        node: A node with ``author`` or a user.

    Returns:
        The login.
    """
    return ((node or {}).get("author") or {}).get("login") or ""


def applying_commits(pulls: list[dict | None]) -> list[dict]:
    """The commits named "Apply suggestion..." of pull requests: they need their authors.

    Args:
        pulls: The pull requests as GitHub answered the query of threads; None for missing.

    Returns:
        The commits, with ``id``, as they are in the pull requests.

    Examples:
        >>> commit = {"id": "c1", "messageHeadline": "Apply suggestions from code review"}
        >>> other = {"id": "c2", "messageHeadline": "Fix"}
        >>> pull = {"commits": {"nodes": [{"commit": commit}, {"commit": other}]}}
        >>> [c["id"] for c in applying_commits([pull, None])]
        ['c1']
    """
    found = []
    for pull in pulls:
        for node in ((pull or {}).get("commits") or {}).get("nodes") or []:
            commit = (node or {}).get("commit") or {}
            if commit.get("id") and APPLY.search(commit.get("messageHeadline") or ""):
                found.append(commit)
    return found


def logins_of(commit: dict) -> set[str]:
    """The authors and co-authors of a commit, lowercase.

    Args:
        commit: The commit as GitHub answered it: ``author`` and, if read, ``authors``.

    Returns:
        The logins; those without an account on GitHub are left out.

    Examples:
        >>> logins_of({"author": {"user": {"login": "Ann"}}, "authors": {"nodes": [None]}})
        {'ann'}
    """
    found = {((commit.get("author") or {}).get("user") or {}).get("login") or ""}
    for author in (commit.get("authors") or {}).get("nodes") or []:
        found.add(((author or {}).get("user") or {}).get("login") or "")
    return {login.lower() for login in found} - {""}


def commits_of(data: dict) -> list[tuple[datetime | None, str, set[str]]]:
    """The commits of a pull request: when, the first line of the message, and the authors.

    Args:
        data: The pull request as GitHub answered the query of threads.

    Returns:
        The time, the headline and the logins (lowercase) of each commit.
    """
    found = []
    for node in ((data.get("commits") or {}).get("nodes")) or []:
        commit = (node or {}).get("commit") or {}
        when = parse_datetime(commit.get("committedDate") or "")
        found.append((when, commit.get("messageHeadline") or "", logins_of(commit)))
    return found


def status_of(
    comment: dict,
    later: list[dict],
    thread: dict,
    commits: list[tuple[datetime | None, str, set[str]]],
    pr_author: str,
) -> tuple[str, str]:
    """The status of a suggestion and why (see the rules at the top of this module).

    Args:
        comment: The comment with the suggestion.
        later: The comments after it in its thread.
        thread: The thread: ``isResolved`` and ``resolvedBy``.
        commits: The commits of the pull request (``commits_of``).
        pr_author: The login of the author of the pull request.

    Returns:
        The status (``applied``, ``unknown`` or ``open``) and the reason:
        ``commit-suggestion``, ``author-commit``, ``author-replied``, ``resolved``,
        ``answered-with-suggestion``, or "" for an open one.
    """
    suggester = login_of(comment).lower()
    author = pr_author.lower()
    at = parse_datetime(comment["createdAt"])
    after = [(headline, logins) for when, headline, logins in commits if at and when and when > at]
    changed = bool(comment.get("outdated"))
    if changed and any(APPLY.search(h) and suggester in logins for h, logins in after):
        return APPLIED, "commit-suggestion"
    if changed and any(author in logins for _, logins in after):
        return APPLIED, "author-commit"
    if author and any(login_of(c).lower() == author for c in later):
        return APPLIED, "author-replied"
    if thread.get("isResolved"):
        return UNKNOWN, "resolved"
    if any(is_suggestion(c.get("body") or "") for c in later):
        return UNKNOWN, "answered-with-suggestion"
    return OPEN, ""


def suggestions_of(data: dict, pr_author: str) -> list[dict]:
    """The suggestions of a pull request with their status and who wrote last in the thread.

    Args:
        data: The pull request as GitHub answered the query of threads.
        pr_author: The login of the author of the pull request.

    Returns:
        For each suggestion: ``comment_id``, ``url``, ``author``, ``created_at``, ``path``,
        ``status``, ``reason``, ``resolved``, ``resolved_by``, and of the author of the pull
        request and the suggester, who wrote last in the thread: ``last_by``, ``last_role``
        (``author`` or ``suggester``), ``last_at`` and ``last_url``.
    """
    commits = commits_of(data)
    found = []
    for thread in ((data.get("reviewThreads") or {}).get("nodes")) or []:
        comments = [c for c in ((thread.get("comments") or {}).get("nodes") or []) if c]
        for index, comment in enumerate(comments):
            if not is_suggestion(comment.get("body") or ""):
                continue
            later = comments[index + 1 :]
            status, reason = status_of(comment, later, thread, commits, pr_author)
            suggester = login_of(comment)
            people = {pr_author.lower(): "author", suggester.lower(): "suggester"}
            if pr_author.lower() == suggester.lower():
                people = {pr_author.lower(): "author"}
            last = None
            for written in [comment, *later]:
                if login_of(written).lower() in people:
                    last = written
            found.append(
                {
                    "comment_id": comment.get("databaseId") or 0,
                    "url": comment.get("url") or "",
                    "author": suggester,
                    "created_at": parse_datetime(comment["createdAt"]),
                    "path": comment.get("path") or "",
                    "status": status,
                    "reason": reason,
                    "resolved": bool(thread.get("isResolved")),
                    "resolved_by": ((thread.get("resolvedBy") or {}).get("login") or ""),
                    "last_by": login_of(last),
                    "last_role": people.get(login_of(last).lower(), "") if last else "",
                    "last_at": parse_datetime(last["createdAt"]) if last else None,
                    "last_url": (last or {}).get("url") or "",
                }
            )
    return found
