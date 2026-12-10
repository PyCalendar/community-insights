import random
from datetime import UTC, datetime, timedelta

from ..github import RateLimit

PEOPLE = [
    ("ada", "MEMBER", "London"),
    ("grace", "OWNER", "New York"),
    ("linus", "COLLABORATOR", "Portland"),
    ("margaret", "CONTRIBUTOR", "Boston"),
    ("tim", "CONTRIBUTOR", "Geneva"),
    ("barbara", "NONE", "Berlin"),
    ("ken", "FIRST_TIME_CONTRIBUTOR", "Tokyo"),
    ("radia", "NONE", "Sydney"),
]
BOTS = ["dependabot", "pre-commit-ci"]
START = datetime(2025, 1, 6, tzinfo=UTC)


class DemoClient:
    """Answers the queries of the sync with made up data.

    Answers the queries of the sync like GitHub would, with made up pull requests, issues,
    comments and reviews. The same seed gives the same data.
    """

    def __init__(self, seed: int = 1, prs: int = 80, issues: int = 60):
        """Made up data that the sync reads like GitHub's answers.

        Args:
            seed: The seed of the random numbers: the same seed gives the same data.
            prs: How many pull requests to make up.
            issues: How many issues to make up.
        """
        self.random = random.Random(seed)
        self.items = {
            "pullRequests": self.make(prs, pr=True),
            "issues": self.make(issues, pr=False),
        }
        self.commits = self.make_commits(prs * 3)
        self.requests = 0
        self.rate = RateLimit()

    def when(self, after: datetime, hours: float) -> datetime:
        """A random time after another one, about `hours` later on average.

        Args:
            after: The time before.
            hours: The average of the hours after it.

        Returns:
            The time.
        """
        return after + timedelta(hours=self.random.expovariate(1 / hours))

    def node(self, login, association, at, typename="User", key="createdAt"):
        """A comment or review as GitHub answers it.

        Args:
            login: Who wrote it.
            association: Their status in the repository, such as ``MEMBER``.
            at: When.
            typename: ``User`` or ``Bot``.
            key: The name of the time: ``createdAt`` or ``submittedAt`` for reviews.

        Returns:
            The comment or review.
        """
        return {
            key: at.isoformat(),
            "author": {"login": login, "__typename": typename},
            "authorAssociation": association,
        }

    def responses(self, author: str, created: datetime) -> list[dict]:
        """Made up comments of bots and people on an item, not of its author.

        Args:
            author: The author of the item.
            created: When the item was created.

        Returns:
            The comments, oldest first.
        """
        found = []
        if self.random.random() < 0.4:
            found.append(
                self.node(self.random.choice(BOTS), "NONE", self.when(created, 0.2), "Bot")
            )
        for _ in range(self.random.randint(0, 4)):
            login, association, _ = self.random.choice(PEOPLE)
            if login != author:
                found.append(self.node(login, association, self.when(created, 30)))
        return sorted(found, key=lambda n: n["createdAt"])

    def make(self, count: int, pr: bool) -> list[dict]:
        """Made up pull requests or issues, at made up working hours.

        Args:
            count: How many.
            pr: True for pull requests, False for issues.

        Returns:
            The items, as GitHub answers them.
        """
        found = []
        for number in range(1, count + 1):
            author, association, _ = self.random.choice(PEOPLE)
            # working hours in their part of the world, on any day of the year
            created = START + timedelta(
                days=self.random.uniform(0, 600), hours=self.random.gauss(0, 4)
            )
            comments = self.responses(author, created)
            last = max([created] + [datetime.fromisoformat(c["createdAt"]) for c in comments])
            closed = self.random.random() < 0.7
            item = {
                "id": f"{'pr' if pr else 'issue'}{number}",
                "number": number,
                "title": f"{'Change' if pr else 'Problem'} number {number}",
                "state": "CLOSED" if closed else "OPEN",
                "createdAt": created.isoformat(),
                "updatedAt": last.isoformat(),
                "closedAt": (last + timedelta(hours=1)).isoformat() if closed else None,
                "author": {"login": author, "__typename": "User"},
                "authorAssociation": association,
                "comments": {
                    "pageInfo": {"hasNextPage": False, "endCursor": None},
                    "nodes": comments,
                },
            }
            if pr:
                reviewer, role, _ = self.random.choice(PEOPLE[:3])
                reviews = (
                    []
                    if reviewer == author
                    else [self.node(reviewer, role, self.when(created, 20), key="submittedAt")]
                )
                merged = closed and self.random.random() < 0.8
                # the author pushes after the review, or does not
                pushed = [created] + (
                    [last + timedelta(hours=1)] if self.random.random() < 0.7 else []
                )
                item.update(
                    merged=merged,
                    mergedAt=None,
                    mergedBy={"login": reviewer} if merged else None,
                    commits={
                        "nodes": [
                            {
                                "commit": {
                                    "committedDate": at.isoformat(),
                                    "author": {"user": {"login": author}},
                                }
                            }
                            for at in pushed
                        ]
                    },
                    timelineItems={
                        "nodes": [{"actor": {"login": author if merged else reviewer}}]
                        if closed
                        else []
                    },
                    reviews={
                        "pageInfo": {"hasNextPage": False, "endCursor": None},
                        "nodes": reviews,
                    },
                )
            found.append(item)
        return found

    @staticmethod
    def with_threads(item: dict | None) -> dict | None:
        """A pull request with review threads: a suggestion of its reviewer, by its number.

        The same number gives the same threads, without the random numbers of the other data:
        every fourth one is applied (the author replied), open, resolved by the author (unknown),
        or has no suggestion.

        Args:
            item: The pull request as the demo made it; None for none.

        Returns:
            The pull request with ``reviewThreads``.
        """
        if item is None:
            return None
        reviews = (item.get("reviews") or {}).get("nodes") or []
        author = (item.get("author") or {}).get("login", "")
        if not reviews or item["number"] % 4 == 3:
            return {**item, "reviewThreads": {"nodes": []}}
        reviewer = reviews[0]["author"]["login"]
        at = datetime.fromisoformat(reviews[0]["submittedAt"])
        url = f"https://github.com/demo/community/pull/{item['number']}#discussion_r"
        comments = [
            {
                "databaseId": item["number"] * 10,
                "body": "Maybe like this?\n```suggestion\nreturn value\n```",
                "url": f"{url}{item['number'] * 10}",
                "createdAt": at.isoformat(),
                "outdated": False,
                "path": "src/demo.py",
                "author": {"login": reviewer},
            }
        ]
        kind = item["number"] % 4
        if kind == 0:
            comments.append(
                {
                    "databaseId": item["number"] * 10 + 1,
                    "body": f"Done in {item['number']:04d}abc.",
                    "url": f"{url}{item['number'] * 10 + 1}",
                    "createdAt": (at + timedelta(hours=3)).isoformat(),
                    "outdated": False,
                    "path": "src/demo.py",
                    "author": {"login": author},
                }
            )
        resolved = kind == 2
        thread = {
            "isResolved": resolved,
            "resolvedBy": {"login": author} if resolved else None,
            "comments": {"nodes": comments},
        }
        return {**item, "reviewThreads": {"nodes": [thread]}}

    def make_commits(self, count: int) -> list[dict]:
        """Made up commits of the first people, newest first.

        Args:
            count: How many.

        Returns:
            The commits, as GitHub answers them.
        """
        found = []
        for number in range(count):
            login, _, _ = self.random.choice(PEOPLE[:5])
            at = START + timedelta(days=self.random.uniform(0, 600), hours=self.random.gauss(0, 4))
            found.append(
                {
                    "oid": f"{number:040x}",
                    "committedDate": at.isoformat(),
                    "author": {"name": login.title(), "user": {"login": login}},
                }
            )
        return sorted(found, key=lambda c: c["committedDate"], reverse=True)

    async def graphql(self, query: str, **variables) -> dict:
        """Answer a query of the sync like GitHub would: the commits or a page of items.

        Args:
            query: The GraphQL query of the sync.
            **variables: Its variables, such as the cursor of a page.

        Returns:
            The data, as GitHub answers it.
        """
        self.requests += 1
        if "nodes(ids: $ids)" in query:  # the details and the review threads
            known = {i["id"]: i for i in self.items["pullRequests"]}
            return {"nodes": [self.with_threads(known.get(i)) for i in variables["ids"]]}
        if "history(first: 100" in query:
            history = {
                "totalCount": len(self.commits),
                "pageInfo": {"hasNextPage": False, "endCursor": None},
                "nodes": self.commits,
            }
            return {"repository": {"defaultBranchRef": {"target": {"history": history}}}}
        field = "pullRequests" if "pullRequests(" in query else "issues"
        nodes = sorted(self.items[field], key=lambda i: i["updatedAt"], reverse=True)
        page = {
            "totalCount": len(nodes),
            "pageInfo": {"hasNextPage": False, "endCursor": None},
            "nodes": nodes,
        }
        return {"repository": {field: page}}

    async def people(self, logins: list[str]) -> dict:
        """The made up names and locations of people.

        Args:
            logins: The logins.

        Returns:
            The profile of each login.
        """
        self.requests += 1
        known = {login: location for login, _, location in PEOPLE}
        return {
            login: {
                "login": login,
                "name": login.title(),
                "location": known.get(login, ""),
                "avatarUrl": "",
            }
            for login in logins
        }
