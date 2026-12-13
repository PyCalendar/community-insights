"""Crawlers may read only what robots.txt allows, also those that do not read robots.txt."""

import pytest
from django.contrib.auth.models import User

from community_insights.crawler_guard import is_crawler
from community_insights.robots_rules import RobotsRules

pytestmark = pytest.mark.django_db

# copied from the log of insight.pycal.org, 2026-12-12
META = "meta-webindexer/1.1 (+https://developers.facebook.com/docs/sharing/webmasters/crawler)"
FIREFOX = "Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0"
SLACK = "Slackbot-LinkExpanding 1.0 (+https://api.slack.com/robots)"


@pytest.mark.parametrize(
    "path", ["/s/o~r/", "/s/o~r/items/?sort=author", "/s/o~r/data/responses.ods", "/dashboard/"]
)
def test_a_crawler_gets_403_where_robots_txt_forbids(client, path):
    """meta-webindexer read the statistics although robots.txt forbids /s/."""
    response = client.get(path, HTTP_USER_AGENT=META)
    assert response.status_code == 403
    assert b"Crawlers may not read this page" in response.content
    assert b"reference/errors.html#community_insights.errors.visitors.CrawlerRefused" in (
        response.content
    )


@pytest.mark.parametrize("path", ["/", "/about/", "/explore/", "/robots.txt"])
def test_a_crawler_reads_what_robots_txt_allows(client, path):
    """The start page, About, Explore and robots.txt stay open for crawlers."""
    assert client.get(path, HTTP_USER_AGENT=META).status_code == 200


@pytest.mark.parametrize("agent", [FIREFOX, SLACK, "", "Uptime-Kuma/2.0.2"])
def test_people_and_link_previews_are_not_refused(client, agent):
    """Browsers, the link previews of chats and monitors are not crawlers."""
    assert client.get("/s/nobody~nothing/", HTTP_USER_AGENT=agent).status_code == 404


def test_a_signed_in_crawler_is_not_refused(client):
    """Somebody signed in with the user agent of a crawler uses the site."""
    client.force_login(User.objects.create_user("ann"))
    assert client.get("/s/nobody~nothing/", HTTP_USER_AGENT=META).status_code == 404


def test_the_agents_of_crawlers_are_settings(client, settings):
    """CRAWLER_AGENTS and LINK_PREVIEW_AGENTS choose; "" lets every crawler in."""
    settings.CRAWLER_AGENTS = ""
    assert client.get("/s/nobody~nothing/", HTTP_USER_AGENT=META).status_code == 404
    settings.CRAWLER_AGENTS = "webindexer"
    settings.LINK_PREVIEW_AGENTS = ""
    assert client.get("/s/o~r/", HTTP_USER_AGENT=META).status_code == 403
    assert client.get("/s/nobody~nothing/", HTTP_USER_AGENT=SLACK).status_code == 404


@pytest.mark.parametrize(
    ("agent", "crawler"),
    [
        (META, True),
        ("Mozilla/5.0 (compatible; GPTBot/1.2; +https://openai.com/gptbot)", True),
        ("Mozilla/5.0 (compatible; bingbot/2.0)", True),
        ("Sogou web spider/4.0", True),
        ("facebookexternalhit/1.1", False),
        (FIREFOX, False),
        ("", False),
    ],
)
def test_crawlers_are_known_by_their_agent(agent, crawler):
    """The agents that name a crawler, without the link previews."""
    assert is_crawler(agent) is crawler


def test_the_rules_are_those_of_the_site():
    """The guard reads static/robots.txt, the file the site serves."""
    rules = RobotsRules.of_site()
    assert rules.forbids("/s/o~r/")
    assert not rules.forbids("/badge/s/o~r.svg")
