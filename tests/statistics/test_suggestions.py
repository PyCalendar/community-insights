"""Code suggestions: what one is, and when it is applied, open or unknown."""

import pytest

from community_insights.stats.suggestion_summary import SuggestionSummary
from community_insights.sync.suggestions import (
    APPLIED,
    OPEN,
    UNKNOWN,
    is_suggestion,
    suggestions_of,
)

SUGGESTED = "Better so?\n```suggestion\nx = 1\n```"


def comment(login, minute, body=SUGGESTED, outdated=False, number=None):
    """A review comment as GitHub answers it.

    Args:
        login: Who wrote it.
        minute: When, in minutes after 10:00 on 5 January 2026.
        body: Its text.
        outdated: Whether its lines changed since.
        number: Its id; by the minute.

    Returns:
        The comment.
    """
    return {
        "databaseId": number or minute,
        "body": body,
        "url": f"https://github.com/o/r/pull/1#discussion_r{number or minute}",
        "createdAt": f"2026-01-05T10:{minute:02d}:00Z",
        "outdated": outdated,
        "path": "a.py",
        "author": {"login": login},
    }


def thread(*comments, resolved_by=None):
    """A review thread.

    Args:
        *comments: Its comments.
        resolved_by: Who resolved it; None if it is not resolved.

    Returns:
        The thread.
    """
    return {
        "isResolved": resolved_by is not None,
        "resolvedBy": {"login": resolved_by} if resolved_by else None,
        "comments": {"nodes": list(comments)},
    }


def pull(*threads, commits=()):
    """A pull request with review threads and commits.

    Args:
        *threads: Its threads.
        commits: (minute, headline, logins of the authors) of its commits; the first login is
            the author, the others co-authors.

    Returns:
        The pull request.
    """
    return {
        "id": "pr1",
        "reviewThreads": {"nodes": list(threads)},
        "commits": {
            "nodes": [
                {
                    "commit": {
                        "committedDate": f"2026-01-05T10:{minute:02d}:00Z",
                        "messageHeadline": headline,
                        "author": {"user": {"login": authors[0]} if authors else None},
                        "authors": {"nodes": [{"user": {"login": a}} for a in authors]},
                    }
                }
                for minute, headline, authors in commits
            ]
        },
    }


def status(data, author="ann"):
    """The statuses and reasons of the suggestions of a pull request.

    Args:
        data: The pull request.
        author: Its author.

    Returns:
        (status, reason) of each suggestion.
    """
    return [(s["status"], s["reason"]) for s in suggestions_of(data, author)]


def test_a_suggestion_has_suggested_code():
    """A block of suggested code, not any code, not plain text."""
    assert is_suggestion(SUGGESTED)
    assert is_suggestion("  ````suggestion\ny\n````")
    assert not is_suggestion("```python\nx = 1\n```")
    assert not is_suggestion("I suggest to rename it.")
    data = pull(thread(comment("bob", 1, "Rename it?"), comment("ann", 2, "ok")))
    assert suggestions_of(data, "ann") == [], "comments without suggested code are no suggestions"


def test_committed_from_github():
    """Commit suggestion: a later commit "Apply suggestion" with the suggester, lines changed."""
    data = pull(
        thread(comment("bob", 1, outdated=True)),
        commits=[(5, "Apply suggestions from code review", ["ann", "bob"])],
    )
    assert status(data) == [(APPLIED, "commit-suggestion")]


@pytest.mark.parametrize(
    ("outdated", "commit"),
    [
        (False, (5, "Apply suggestions from code review", ["cid", "bob"])),  # lines unchanged
        (True, (0, "Apply suggestions from code review", ["cid", "bob"])),  # before it
        (True, (5, "Apply suggestions from code review", ["cid", "dan"])),  # of another
    ],
)
def test_not_committed_from_github(outdated, commit):
    """Each of the conditions is needed; cid is not the author of the pull request."""
    data = pull(thread(comment("bob", 1, outdated=outdated)), commits=[commit])
    assert status(data) == [(OPEN, "")]


def test_changed_by_the_author():
    """A later commit of the author changed the lines of the suggestion."""
    data = pull(thread(comment("bob", 1, outdated=True)), commits=[(5, "Fix it", ["ann"])])
    assert status(data) == [(APPLIED, "author-commit")]
    co = pull(thread(comment("bob", 1, outdated=True)), commits=[(5, "Fix", ["cid", "Ann"])])
    assert status(co) == [(APPLIED, "author-commit")], "as a co-author, in any case"


@pytest.mark.parametrize(
    ("outdated", "commit"),
    [
        (False, (5, "Fix it", ["ann"])),  # the lines did not change
        (True, (0, "Fix it", ["ann"])),  # before the suggestion
        (True, (5, "Fix it", ["cid"])),  # of somebody else
        (True, (5, "Fix it", [])),  # of nobody on GitHub
    ],
)
def test_not_changed_by_the_author(outdated, commit):
    """The lines changed, after the suggestion, by the author: all are needed."""
    data = pull(thread(comment("bob", 1, outdated=outdated)), commits=[commit])
    assert status(data) == [(OPEN, "")]


def test_the_author_replied():
    """Any later comment of the author in the thread: they took it up."""
    data = pull(thread(comment("bob", 1), comment("ann", 3, "Thanks, done!")))
    assert status(data) == [(APPLIED, "author-replied")]
    no = pull(thread(comment("bob", 1), comment("Ann", 3, "No, I keep it.")))
    assert status(no) == [(APPLIED, "author-replied")], "also when turned down"


def test_a_reply_of_somebody_else_is_no_success():
    """A third person or the suggester writes: not taken up by the author."""
    data = pull(
        thread(comment("bob", 1), comment("cid", 2, "Done in 3f2c9ab."), comment("bob", 3, "?"))
    )
    assert status(data) == [(OPEN, "")]


@pytest.mark.parametrize("resolver", ["bob", "ann", "cid"])
def test_resolved_without_a_success(resolver):
    """Resolved by anybody, without a reply or a change of the author: unknown."""
    assert status(pull(thread(comment("bob", 1), resolved_by=resolver))) == [(UNKNOWN, "resolved")]


def test_resolved_after_a_success():
    """A change of the author wins over the resolution."""
    data = pull(
        thread(comment("bob", 1, outdated=True), resolved_by="ann"),
        commits=[(5, "Fix it", ["ann"])],
    )
    assert status(data) == [(APPLIED, "author-commit")]


def test_answered_with_another_suggestion():
    """The suggester answers with another suggestion: the first is unknown, the answer open."""
    data = pull(thread(comment("bob", 1), comment("bob", 2, SUGGESTED)))
    assert status(data) == [(UNKNOWN, "answered-with-suggestion"), (OPEN, "")]


def test_the_author_answers_with_a_suggestion():
    """The author answers with code: a reply of the author."""
    data = pull(thread(comment("bob", 1), comment("ann", 2, SUGGESTED)))
    assert status(data)[0] == (APPLIED, "author-replied")


def test_open():
    """Nothing happened: open."""
    assert status(pull(thread(comment("bob", 1)))) == [(OPEN, "")]


def test_who_wrote_last_in_the_thread():
    """Of the author and the suggester, who wrote last; a third person does not count."""
    data = pull(thread(comment("bob", 1), comment("ann", 2, "Why?"), comment("cid", 3, "+1")))
    found = suggestions_of(data, "ann")[0]
    assert (found["last_by"], found["last_role"]) == ("ann", "author")
    assert found["last_url"].endswith("discussion_r2")
    data = pull(thread(comment("bob", 1)))
    found = suggestions_of(data, "ann")[0]
    assert (found["last_by"], found["last_role"]) == ("bob", "suggester")


def test_a_suggestion_on_the_own_pull_request():
    """The author suggests to themself: the author wrote last."""
    found = suggestions_of(pull(thread(comment("Ann", 1))), "ann")[0]
    assert found["last_role"] == "author"


def test_a_deleted_account_and_empty_answers():
    """No author, no threads, no commits: nothing breaks."""
    data = {"id": "x", "reviewThreads": None, "commits": None}
    assert suggestions_of(data, "ann") == []
    ghost = comment("bob", 1)
    ghost["author"] = None
    assert status(pull(thread(ghost))) == [(OPEN, "")]


@pytest.mark.parametrize(
    ("counts", "colour", "message"),
    [
        ((3, 0, 0), "green", "3/3 suggestions applied"),
        ((2, 1, 0), "red", "2/3 suggestions applied"),
        ((2, 1, 1), "red", "2/4 suggestions applied"),
        ((2, 0, 1), "yellow", "2/3 suggestions applied"),
        ((0, 0, 1), "yellow", "0/1 suggestions applied"),
        ((0, 0, 0), "grey", "no suggestions"),
    ],
)
def test_the_colours_of_the_badges(counts, colour, message):
    """Green: all applied; red: one open; yellow: applied or unknown; grey: none."""
    summary = SuggestionSummary(*counts)
    assert (summary.status, summary.message) == (colour, message)
