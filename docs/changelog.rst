.. _change-log:

=========
Changelog
=========

Changes are collected as small files in `news/ <https://github.com/PyCalendar/community-insights/tree/main/news>`_, where the changes not released yet can be read, and joined into this page when a version is released (see :doc:`release`). The newest changes are listed first.

.. towncrier release notes start

0.13.2 (2026-12-21)
-------------------

Bug fixes
~~~~~~~~~

- The start page asks the cache about a quarter as often: a card reads when its data last changed in one request instead of one per table.


0.13.1 (2026-12-21)
-------------------

Bug fixes
~~~~~~~~~

- The progress bars on the start page, Explore, the dashboard and the pages of a scope count the items read again only when the data of their repositories changes, not on each visit.


0.13.0 (2026-12-21)
-------------------

New features
~~~~~~~~~~~~

- Each repository has its own stamp of the data: a fetch of one repository no longer throws away the charts, badges and pages kept of all others. The writes of a fetch are short (a median of 1.5 ms, at most 0.7 seconds, measured with 500 items) and pages that only read never wait for them.


0.12.4 (2026-12-21)
-------------------

Bug fixes
~~~~~~~~~

- The service was seen down because the start page took 4 to 22 seconds on each visit: the cache in files was full after 300 entries and deleted entries by chance, also the notes of when each table was written, so nothing stayed kept until the data changes. With Redis (``REDIS_URL``), the cache is now in Redis, which drops the keys used least recently; without it, the cache in files holds 20000 entries.


0.12.3 (2026-12-21)
-------------------

Maintenance
~~~~~~~~~~~

- The check of the live site after a deploy solves the puzzle against bots when the site is under heavy load, as a browser does; the first statistics after a deploy are slow enough to start it.


0.12.2 (2026-12-21)
-------------------

Bug fixes
~~~~~~~~~

- The charts, badges and pages that are kept until the data changes now stay kept: the fetch worker changed the stamp of the data every minute by looking for jobs left running, and a running fetch changed it with every request to GitHub, so nothing was kept for longer than a minute and the start page took 5 to 30 seconds.


0.12.1 (2026-12-21)
-------------------

Bug fixes
~~~~~~~~~

- The start page and Explore keep the numbers of their cards until the data changes, instead of reading all items of each repository on every visit, which made the start page take up to 20 seconds.


0.12.0 (2026-12-21)
-------------------

New features
~~~~~~~~~~~~

- Under heavy load, every visitor who is not signed in solves the puzzle first, and the puzzle says that the site is under heavy load (``django-slow-bot-visitors`` 0.5, ``LOAD_SLOW_PER_MINUTE``, ``LOAD_SLOW_SECONDS``, ``LOAD_HOLD_SECONDS``). Who solved it goes on as usual; badges, charts and downloads are never held up.
- Visitors who are not signed in and badges queue a fetch again, but only for repositories read longer ago than ``AUTO_FETCH_STALE_HOURS``, a day by default; the requests that come at the same time share one check, which queues at most one fetch. No page waits for it.


Maintenance
~~~~~~~~~~~

- Every dependency is pinned to an exact version.


0.11.1 (2026-12-20)
-------------------

Bug fixes
~~~~~~~~~

- The page of replies keeps its pull requests until the data changes: another order of the table only sorts them. A crawler that walked all orders of the table of every scope made the site compute the replies again for each and kept it busy.


0.11.0 (2026-12-20)
-------------------

Breaking changes
~~~~~~~~~~~~~~~~

- No page, badge or form waits for GitHub any more: only the fetch worker reads it, in the background. When a signed-in person opens the page of replies, a fetch of what changed is queued and the progress bar follows it; visitors who are not signed in and the badges start no fetch and show what the last fetch read. The page *Fetch* estimates from the totals in the database; the worker counts new repositories once a minute. ``AUTO_FETCH_TIMEOUT`` and ``AUTO_FETCH_BADGE_TIMEOUT`` are gone. Under a crawler that changed its address on every request, the pages that waited for GitHub took all threads of the site, and it answered after 15 to 45 seconds.


New features
~~~~~~~~~~~~

- The badges of replies and suggestions are kept until the data changes, as the charts are: a browser or the image proxy of GitHub that has one gets *304 Not Modified*.


0.10.1 (2026-12-20)
-------------------

Bug fixes
~~~~~~~~~

- The commits of a branch merged with a merge commit are read: a fetch read only the commits newer than the last fetch, and the commits of a branch are older, so they did not count. The next fetch of each repository reads the commits of the pull requests merged since commits are read, on 2026-10-27.
- The page of a person counts all their comments and reviews at the top, as its chart *Contributions per month* does, also those on their own pull requests and issues; *on items of others* shows the part of them that the contributors table counts. Before, a person who answered the reviews of their own pull request showed *1 / 0 / 0* next to a chart with 7 comments and 16 reviews.


0.10.0 (2026-12-14)
-------------------

New features
~~~~~~~~~~~~

- **About** shows how the protection against bots runs: with Redis, without it, or with a Redis that does not answer; the live check of the CI requires Redis (``LIVE_BOTS``).


0.9.1 (2026-12-14)
------------------

Bug fixes
~~~~~~~~~

- The image of 0.9.0 was not published: the new check of ``docker-compose.yml`` read the ports of Redis wrong; 0.9.1 has the same changes.


0.9.0 (2026-12-14)
------------------

Breaking changes
~~~~~~~~~~~~~~~~

- The setting ``TRUSTED_PROXIES`` is gone: the site believes ``X-Forwarded-For`` from proxies in private networks (``DJANGO_WAF_TRUSTED_PROXIES``), such as the nginx of the image and a proxy with TLS in the same Docker network. Remove ``TRUSTED_PROXIES`` from ``.env``; a proxy at a public address in front is not supported. ``django-ratelimit`` is no longer used.


New features
~~~~~~~~~~~~

- The protection against bots is now the package ``django-slow-bot-visitors``, shared with dashboard.pycal.org, on ``django-waf``. With Redis (``REDIS_URL``), ``django-waf`` blocks addresses that attack the site, finds crawlers spread over many addresses, and sends visitors it doubts to a puzzle in JavaScript before pages, never before badges, charts and downloads; people who are signed in pass. ``docker-compose.yml`` starts Redis in memory, on a network of its own without the internet. The limits of pages and downloads stay, and scripts such as curl still download the tables.


0.8.1 (2026-12-13)
------------------

Bug fixes
~~~~~~~~~

- Django 5.2.20, which fixes the critical CVE-2026-132092; the image of 0.8.0 was not published.


0.8.0 (2026-12-13)
------------------

New features
~~~~~~~~~~~~

- Crawlers may read only what robots.txt allows, also those that do not read it, such as meta-webindexer: they get 403 for the statistics (``CRAWLER_AGENTS``, ``LINK_PREVIEW_AGENTS``). Visitors without an account may open 60 pages a minute and 600 an hour, and download 10 tables an hour, per address (``VISITOR_PAGES_PER_MINUTE``, ``VISITOR_PAGES_PER_HOUR``, ``VISITOR_DOWNLOADS_PER_HOUR``); people who are signed in have no limit. The nginx of the image takes the address of the visitor from proxies in private networks and logs it with the time each answer took.
- The Python tests run in parallel with pytest-xdist: ``make test`` takes less than half the time.


0.7.1 (2026-12-11)
------------------

Bug fixes
~~~~~~~~~

- A fetch interrupted by a restart of the server, such as a deploy, stayed *running* and blocked all later fetches of its repository; pages and badges of that repository were no longer updated. Running jobs now show that they are alive, and the worker puts the ones that have been silent for 10 minutes back into the queue.


0.7.0 (2026-12-10)
------------------

New features
~~~~~~~~~~~~

- A code suggestion now counts as applied when the author of the pull request took it up: they committed it from GitHub, alone or in a batch, changed its lines in a later commit, or replied to it. The pages, tables, badges and JSON all use this rule. Pull requests are read once more to learn the author of each commit.


0.6.0 (2026-11-26)
------------------

New features
~~~~~~~~~~~~

- A page of a project whose repositories are all public, such as ``/s/1/suggestions/``, leads to the same page at its public address, such as ``/s/collective~icalendar/suggestions/``, also for visitors who are not signed in; the dashboard links the public addresses.
- All review threads, comments and commits of a pull request are read for its suggestions, no longer only the first ones; those read before are read again once with the next fetch. The estimate of a fetch counts these requests.
- Every list of the site has the same pager: previous, a drop-down to jump to a page, and next.
- The badge of a pull request has the same card as the other badges: SVG or PNG, the JSON, and the code for Markdown, reStructuredText, HTML and the address.
- The badge of the suggestions of a pull request reads *suggestions | 3/5*. With ``?number=1`` it starts with the number of the pull request, *PR #12 suggestions | 3/5*, chosen with a checkbox on the page of the pull request.
- The pages of suggestions show the newest suggestion first and filter by the state of the pull request: open, closed or merged, only open ones at first.
- The tables of suggestions have a column *Resolved by* with the handle of who resolved the thread, and *Last in the thread* shows only the handle.


0.5.0 (2026-11-25)
------------------

New features
~~~~~~~~~~~~

- Links to GitHub have the mark of GitHub in front of them.
- New pages Suggestions, for a project, a person and a pull request: the code suggestions of reviews grouped by pull request, applied, open or unknown, with filters and who wrote last in the thread. New badges of suggestions for each person and each pull request, such as *PR #12 | 3/5 suggestions applied*, also in the new column *Suggestions addressed* of the pull requests and issues. The badges of a person are at ``/s/<scope>/badges/<login>/``.


0.4.0 (2026-11-25)
------------------

New features
~~~~~~~~~~~~

- A commit is no reply to feedback any more: only text of the author is, a comment or a review comment. The checkbox *Commits count as a reply* (``commits=1``) on Replies, the pages of a person and the badges counts commits again; the links of the page keep the choice.
- A statistical trend says first whether it is significant, then how much the count changes, with its error margin and confidence interval.
- After each deploy, the CI checks the live site as a visitor: it waits until the site runs the commit pushed, then opens the public pages and the pages of one public repository (`make check-live`).
- Every chart keeps its space while it loads and shows a loading animation, so the text of the page does not move when the chart appears.
- New page Countries: a map of the world shows where the contributors of a project are from, with *X/Y contributors mapped*, a tool tip per country, dots for clear cities, zoom, and the contributors, their time and the official languages of a country below the map (``#country=DE``). The places of the locations are found once with GeoNames and, for the rest, OpenStreetMap Nominatim, and kept in the database (``NOMINATIM_URL``, ``NOMINATIM_PER_FETCH``).
- New page Languages: an estimate of the languages of the contributors from the official languages of their countries and regions (CLDR), ranked by the contributors, with the countries each comes from.
- New page Reviews: the reviews of pull requests by collaborators and by others, compared with the time before; their kinds (approved, changes requested, commented) as a chart and a table; reviews over time with a statistical trend; and how many reviews pull requests had until they were merged. The fetch now reads the kind of every review, also of pull requests read before.
- Open draft pull requests no longer count as open pull requests: Replies, the reply badges and the page of a person leave them out by default. The checkbox *Count drafts as open pull requests* (``drafts=1``) counts them; the links of the page keep the choice. The page of a person shows the open drafts apart, and the new query variable ``prs_draft`` counts them.
- The badge of replies says how many pull requests were answered, such as *1/1 PRs answered*, instead of how many were not, such as *0/1 PRs unanswered*.
- The charts of the page Trends can show days, calendar weeks, months or years; automatically the shortest with at most 31 bars. Weeks are named by their calendar week (CW, KW in German).
- The contributors of a country below the map are grouped by city, the city with the most first, so you see who lives in your city. A click on a city of the map marks its group (``#country=IN&city=Pune``).
- The map of the page Countries draws white lines of 2 pixels between the countries, black for countries without contributors, and dark to light green from one contributor to the most. Cities of contributors are green circles whose area grows with their contributors. A box below the map names the country and the city pointed at, the country chosen, or how to use the map; clicking a country works again in browsers that capture the pointer.
- The new page Trends of a project shows issues on one side and pull requests on the other: how many were opened and closed, the contributions and the new contributors, each next to the time just before, with charts per day, week or month. Every statistics page can choose the last 7, 30 or 90 days with one click.
- The page Trends shows a statistical trend of the contributions and of the contributors: how much they grow or shrink per day, week or month, the error margin with the 95 % confidence interval, and whether the trend is statistically significant. The page also says what a contribution is: commits do not count.
- The page Trends shows the pull requests merged apart from those closed without merging, also in its chart, and sorts the new contributors by their handle.
- The site has a robots.txt: crawlers read the start page, Explore, About and the badges, but not the statistics, which are computed on each request and link to hundreds of people. nginx serves it, so crawlers get it also when the site is busy.
- ``make messages`` runs in Docker when GNU gettext is not installed.


Bug fixes
~~~~~~~~~

- Browsers no longer keep old scripts and styles for a week after an update: the static files have a hash of their content in their names and are kept for a year, and files without a hash are asked for again each time.


Documentation
~~~~~~~~~~~~~

- The README and the start page of the documentation link the example at https://insight.pycal.org, with a badge of its status that links to the status page.


0.3.1 (2026-11-08)
------------------

Maintenance
~~~~~~~~~~~

- ``make vale`` also checks the news fragments, so that the change log of a release passes it. The Docker image of 0.3.0 was not published, because its change log did not; 0.3.1 has the changes of 0.3.0.


0.3.0 (2026-11-08)
------------------

New features
~~~~~~~~~~~~

- A response is defined once for the whole site, in the new page *What a response is* of the documentation: a comment, a review, a merge, or a close by somebody other than the author. The list of pull requests and issues, the response times, the badges, the dashboard, Compare repositories, the contributors, the page of a person, Replies and the downloads all use it. A merge now counts as a response everywhere; without a class, the first response is the first one that is not of a bot, also in ``seconds_any`` of the downloads. *waiting* marks only open items that no collaborator or higher has answered yet; a closed item without a response shows *no response*.
- ``SITE_NAME`` names the site, such as in the subjects of its mails, at each start.
- The most active people of the overview leave out the bots; they are still counted.
- The overview loads fast and shows the contributors: how many, by class of people, and the most active. The response times and the badge builder have pages of their own.
- The pages of a project are in one drop-down at the top of each of them, and the menus of the cards of the dashboard and of Explore offer the same pages, from one list: Overview, Response times, Contributors, Pull requests and issues, Replies, Badges. The pages of a person have their own drop-down in the path: Contributions, Replies, Pull requests and issues, Badges.
- The pull requests and issues show their state as the second column, in the colours of GitHub: green open, red closed, purple merged. Kind, state and whether somebody responded are multiple choices, all chosen at first, such as closed and merged together.
- manage.py make_admin makes the account with a confirmed email address an administrator.


Bug fixes
~~~~~~~~~

- The button **Update** returns to the page with its filters, such as those of the list of pull requests and issues.


Documentation
~~~~~~~~~~~~~

- The documentation has a section Tutorials with three tutorials, each on its own page: set up your own installation, your first project, and who replies to feedback. The user guide, the pages, the addresses and the explanations describe the current version.
- The page Badges of the documentation shows every badge of replies in a table, with what each colour means, also the grey badge of somebody who is not on the page, and has an anchor for each kind and colour of badge; the page of a badge links to the description of its colour.


Maintenance
~~~~~~~~~~~

- The versions of the Python packages are pinned in ``uv.lock``: the CI, the Docker image and Read the Docs install exactly these. Badges stay valid SVG with ``anybadge`` 1.18, which writes its own title and label.
- ``certifi`` is 2026.10.23: 2026.7.22 bundled root certificates of ``emSign`` with compromised intermediate keys (GHSA-6q48-6c7w-9gw2).


0.2.0 (2026-11-05)
------------------

New features
~~~~~~~~~~~~

- Administrators have the page **Users** in the menu **Account**: it lists the accounts with the handle of their linked GitHub account and makes them administrators or removes that access. Cache, Admin and Users are in their own section above Sign out.
- The pages of a signed in person are in one drop-down menu, **Account**: Dashboard, Explore, Messages and Downloads; Profile, GitHub access and Classes; Sign out. The button to sign out no longer shows the email address.


Maintenance
~~~~~~~~~~~

- The CI deploys one at a time: a release tag and main pushed together no longer make the second deploy fail.
- nginx forwards requests to gunicorn with HTTP/1.1 instead of HTTP/1.0.


0.1.0 (2026-11-03)
------------------

Breaking changes
~~~~~~~~~~~~~~~~

- ``DEFAULT_SUPERUSER`` is an email address and a password, such as ``admin@example.com:a-long-password``, applied each time the site starts; the form ``name:password`` stops the start.
- Rebuild the project as a Django web application: sign in with GitHub, dashboard, statistics, response time badges. The command line tool before the rewrite is removed; it is in the git history.
- The project is called Contributor Community Insights; the package is ``community-insights``.
- The variables of queries have the names of the command line tool before, grouped by prefix: such as ``user_handle``, ``prs_total``, ``comments_total``, ``hours_to_respond``. More are back: ``commits_total``, ``prs_unmerged``, ``prs_commented``, ``prs_reviewed``, ``issues_commented``, ``user_association``, ``actions_merges``, ``days_to_merge``. Saved queries are renamed; an old name in a query says its new one.


New features
~~~~~~~~~~~~

- A badge can use any statistic of the overview, chosen with ``model``: measured, normal, exponential or Kaplan-Meier; the badge builder has the same choice.
- A page lists the pull requests, issues or both of one person in the repositories of a page (``/s/<scope>/people/<login>/items/``).
- A shared statistic carries the classes of people it was made with: each class has an id such as ``maintainer-3``, and the addresses name them with ``classes`` when they differ from the default ones.
- A web process starts with about 85 MB instead of 290 MB: the libraries of the statistics and charts are loaded when a page first needs them.
- Add SVG badges for the response time at a chosen percentile.
- Add a Docker image for gunicorn that is published to the GitHub container registry.
- Add a dashboard for public and private projects, whole organisations, and views of several projects.
- Add an About page with the version and the licenses of all packages, and a footer with a link to report bugs.
- Add contributor tables and per-person activity charts in the time zone of the browser.
- Add response time statistics and charts with configurable classes of people.
- Badges are drawn by ``anybadge``, which measures the text, and screen readers read them as one image named by their label and value.
- Charts, their data and badges are kept until the data changes, with an ``ETag``: a browser that has the image gets ``304 Not Modified``. The contributors are computed once per change of the data, and looking at a page no longer writes to the database, so the contributors page of collective/icalendar loads in 0.4 instead of 10 seconds.
- Classes of people are moved by drag and drop, and their name and colour are changed in place.
- Classes, tokens and the columns of the contributors table are moved by drag and drop with Sortable.js, also on phones; tokens can now be dragged too.
- Download the data behind every statistic as CSV or JSON; the fits are made with scipy.
- Each account may keep a number of pull requests and issues in its projects (``USER_MAX_ITEMS``, administrators have no limit); the fetch page shows how many are held.
- Every badge is also a PNG and JSON (badge.png, badge.json); the JSON has the spec of shields.io endpoint badges and what the badge counted, for the reply badges the row of the table. The pages that make badges switch between SVG and PNG and link the JSON.
- Every error links to the page of the documentation that explains its topic, such as tokens, classes or queries, next to *What to do*.
- Fetches read the last commits of each pull request and who closed it.
- GitHub access has the buttons "Token for a month" and "Token for a year": they open the form of GitHub for a new token, filled in for this site.
- Keep what is read from GitHub in the database, with the time of last use, a cache page and ``clear_cache``.
- Mail servers on port 465, such as smtp.zoho.com, work: ``EMAIL_USE_SSL`` is read and chosen for that port. Both ``EMAIL_USE_SSL`` and ``EMAIL_USE_TLS`` set to true stop the start with an error.
- More is translated: the details of errors, the descriptions of the query variables and the texts in the charts.
- ODS files are made in the background with a progress bar instead of timing out, and wait a week for the download. Accounts have messages, read and unread: a finished file sends one.
- On a desktop, the heading of a table sticks to the top of the window while the page scrolls.
- On the page of a person, the numbers of pull requests and issues lead to their lists.
- Only administrators see the cache page; pages without access, missing pages and server errors have the look of the site.
- Query the contributors, filter every page by time, list pull requests and issues, compare repositories.
- Read GitHub asynchronously and concurrently within its secondary rate limits; continue stopped fetches.
- Read GitHub in background jobs with a queue, priorities, cancelling, an estimate of the API points and time, and a Downloads page.
- Read from GitHub reads at once, the same on every page and on the cards of the dashboard and of Explore, and always all the pages need: also the commits and closers of pull requests read before these were read. Its drop-down opens the page Fetch to choose what and how much is read.
- Read public repositories without a token, with the quota of the server.
- Running a query, with Enter or the button, scrolls the page so that the query is at the top and its result below it.
- Share points of tokens with everybody on the site, with two sliders per token; ask for more points when they are not enough.
- Share the statistics: **Share** copies the address of a statistics page, and **Share this chart** gives the code of a chart for Markdown, reStructuredText, HTML or as a link, linked to the page it comes from. The badge builder gives the same four formats, and the left side of a badge can be chosen with ``label``.
- Shared addresses open without a sign in: **Share**, **Share this chart** and the link of a badge name the public repositories of a project instead of the project, with the time range, the query and the classes of people, so others see the same page.
- Show errors with what they mean and a link to their description in the documentation.
- Show on every statistics page how complete the data is, its sources, and choose or add sources.
- Sign up with an email address; GitHub can be linked later.
- Switch between a light, a dark and an automatic theme; the charts use the colours of the page.
- The About page links the license of each Python package to its text, read by pip-licenses.
- The About page lists the code taken over from other projects, with its copyright and license, from REUSE.toml.
- The button *Read from GitHub* is named *Update*.
- The charts are easier to read: the bars of the classes stand side by side, the response times per month show durations such as 6h or 1d from 0, the times of the day and the counts have units, and the heat map goes from dark to the full green without white.
- The charts of the overview, of a person and of a query are interactive, with hints over the points, drawn by Chart.js; the SVG stays for sharing.
- The classes of people the site makes are hidden instead of deleted, still sorting people, and link to an explanation of what they are for; the kinds of rules have a reference page linked from each rule.
- The colours of the page are chosen from a menu behind one button with an icon, like in the documentation.
- The columns of the contributors table sort it with a click on their name, link to their explanation, and can be named in words instead of as variables.
- The contributors page helps with queries: the names of the variables are completed while typing, Enter runs the query, the columns are moved by drag and drop or arrows and added from a list, and a link leads to the documentation of queries, as do the errors of queries.
- The contributors table shows ``hours_to_respond`` as a time, such as 2d 4h or 3h 12min; queries still compare hours. The column titles in words start without *the*, and *pull requests opened and merged* is *pull requests merged* (also closed and still open).
- The country of the locations of people: the query variable ``country``, grouping by country, and a tag next to the locations in the countries of Horizon Europe, chosen in the profile.
- The footer shows the version without the commit, such as "Version 0.0.1.dev8"; the page About has the commit.
- The image starts one gunicorn worker instead of two (``WORKERS=1``): each one needs about 300 MB, so the container fits into 600 MB. Set ``WORKERS=2`` for more at once.
- The limits of visitors per address are counted by ``django-ratelimit``.
- The made up demo project disappears from Explore when there are other repositories, and the test of a token skips it.
- The overview draws the Kaplan-Meier curve of each class: the share of the items still waiting for a response, with its confidence band.
- The overview says whether the first responses get faster or slower per month, with its p-value.
- The page Profile shows the email addresses, the password, the linked GitHub account and the tokens of an account, with the pages to change them.
- The page Replies and its badges read what changed on GitHub before they show it, waiting at most ``AUTO_FETCH_TIMEOUT`` seconds (10 by default), with the tokens of the owner of the project or the shared ones; without points left they do not wait.
- The page Replies shows whether the authors of pull requests replied to the comments and reviews they got. Merged pull requests, those their author closed and approvals need no reply. For each person: a green, yellow or red badge, the pull requests replied to and merged as X/Y, those without reply by repository (open and closed), and those somebody else closed. The table can be sorted by dragging its columns into an order; people with an open pull request without reply come first. The page says how many contributors it shows of all.
- The pages are translated: English and German, chosen by the browser or with the switch at the bottom of every page. See "Translate the pages" in the documentation to add or change texts.
- The pages use the width of the window up to 1400 pixels, so that tables fit; on phones the cards are thinner, and the page Replies shows the badge above the shortened handle.
- The progress of fetches and files, and the queries of the contributors page, update without loading the page again (htmx).
- The replies of one person (``/s/<scope>/replies/<login>/``) list all their pull requests with their titles, those without reply first, and why the others need none; the badge links to this page, and its page has the code to copy it.
- The reply badges wait at most ``AUTO_FETCH_BADGE_TIMEOUT`` seconds (4) for a fetch, as GitHub's image proxy waits only seconds, and are kept for an hour.
- The requests to GitHub are sent with httpx, at an even pace kept by aiolimiter.
- The site has the icon of pycal.org in the tab of the browser.
- The site is in Spanish, too; the language is chosen in a drop-down at the bottom of every page.
- The suggested limit of API points in the profile is also the number above which a fetch asks for a limit.
- The table of the response times shows one statistic at a time, chosen with **Statistic**; the one with the lowest standard error comes first. The table explains why Kaplan-Meier counts all items.
- The tables behind the statistics can be downloaded as Parquet, with numbers and times as types.
- The time range (From, To, the last days) is below the data and its button *Update*.
- The time range is a part of a query: **Or the last days** moves with the days, the example queries set their own time range, and saved queries keep theirs.
- The type hints are checked with pyright and ``django-types``: ``make typecheck``, also in the CI.
- The version comes from the git tag of the release, read by hatch-vcs, instead of being written in pyproject.toml.
- Tokens have public uses: besides everybody on this site, a token can be allowed for the badges of replies (all of a scope or one person's), the public pages, or the fetches of visitors of a public scope, each with its own share of the points per hour, listed, changed and removed under GitHub access. The page of a badge adds one for the badge or all badges of its scope. The share of a token for everybody becomes its public use "everybody on this site" (a migration).
- Use several GitHub tokens in order, each with an hourly limit; test them on all projects; warn about tokens that never expire.
- Visitors without an account may add and read only some repositories per address and hour (``VISITOR_SUBMITS_PER_HOUR``, ``VISITOR_FETCHES_PER_HOUR``), so nobody uses up the donated tokens alone. ``TRUSTED_PROXIES`` tells the site how many proxies are in front of it.
- coveralls counts as a bot, and the page **Classes** suggests accounts that answer like bots, mostly within 2 minutes, to add them with one button.


Bug fixes
~~~~~~~~~

- A fetch no longer stops when GitHub answers a query with a server error (502, 504) or something unreadable, as when a query took it too long: the request is tried again, 1, 2 and 4 seconds later.
- A private repository that only a token shared by someone else, or donated to the site, can see is not found, as if it did not exist: the site no longer tells that it is private, and does not add it to a project.
- The GraphQL queries are validated against the schema GitHub publishes; the query of your own repositories no longer declares an unused variable.
- The container is healthy with ``ALLOWED_HOSTS`` set: its health check sent the host 127.0.0.1, which Django refused with 400, so Docker and Sencho saw it unhealthy.
- The container starts faster: the steps before it serves run in one process (``manage.py prepare``), and failed health checks while it starts no longer make it unhealthy, so a deploy that waits for a healthy container does not fail.
- The contributors table shows the total of prs_merged, prs_unmerged, prs_closed and prs_open again, such as 3/5, also when prs_total is no column.
- The documentation builds on Read the Docs again: the package is built with hatchling and contains only ``community_insights``.
- The list of pull requests and issues no longer shows the comment of a bot, such as github-actions, as the first response: the first comment or review of a person counts, as in the statistics.
- The pages to sign up, sign in and manage the account have the look of the site again.
- The query field suggests the names of the variables also for what was typed while the page was still loading.


Documentation
~~~~~~~~~~~~~

- A new page explains how to read the response times: what measured, normal, exponential and Kaplan-Meier show, what each column means and which statistic to trust; the overview links to it.
- A reference page lists every variable, operator, group and error of queries; the errors of queries link to it.
- Add a tutorial to set up an installation with Docker Compose, with the optional steps.
- New pages for queries: all variables in an alphabetical table with an explanation of each, all operators, and how queries are built; the column headers of the contributors table link to their variable.
- The changelog links to news/ on the main branch, where the changes not released yet can be read.
- The documentation has ``make livehtml`` to see it while editing, ``make linkcheck`` for its links, and ``make vale`` without an own installation of Vale. The CI checks the links and the prose; broken links of the documentation are fixed.
- The guide to tokens walks through GitHub's form step by step, with an example, and explains API points and limits; the page GitHub access links to it.
- The links point to the repository at https://github.com/PyCalendar/community-insights.
- The links to the documentation lead to its latest version.
- ``.env.example`` lists every configuration variable in sections, each with an explanation and its default; the configuration reference adds ``PRIVATE_REPOSITORIES``, ``SOURCE_URL`` and ``DOCS_URL``.


Maintenance
~~~~~~~~~~~

- A test runs the fetch worker in a process of its own and fails when it imports a package that is not on its list, such as pandas or matplotlib, so the worker stays small next to gunicorn.
- No JavaScript in the templates any more: confirmations use ``data-confirm`` and ``static/js/confirm.js``, and the time zone is sent by ``static/js/time-zone.js`` instead of the inline script of ``django-tz-detect``. The page title of *GitHub access* no longer shows a script tag.
- One Python package: the code of the app ``community`` is now in ``community_insights``, next to the settings. The tables and the migrations keep their names, so existing databases work as before.
- Test the JavaScript with node, the website in Firefox with behave, and every page and link with a crawler.
- The CI scans the image with Trivy (``make docker-scan``) before it is pushed: critical vulnerabilities that have a fix stop it.
- The browser tests run with pytest and Playwright instead of behave and selenium.
- ``make benchmark`` measures how fast each page and image of a project loads again, and how much memory each request needs.
- ``make run`` runs the fetch worker, too, and creates the superuser admin; ``make run`` and ``make docker-run`` share the database.
- make check-site-links checks every link of the running site with LinkChecker, and make check-vendor checks that static/vendor comes from package-lock.json; both run in the CI.
