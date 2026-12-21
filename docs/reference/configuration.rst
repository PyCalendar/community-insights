=============================
Configuration (environment)
=============================

The application reads its settings from environment variables. With Docker, put them in ``.env`` (see ``.env.example``).

.. list-table::
   :header-rows: 1
   :widths: 25 20 55

   * - Variable
     - Default
     - Meaning
   * - ``GITHUB_CLIENT_ID``
     - none
     - Client ID of the :doc:`OAuth app <../how-to/github-oauth>`. Required to sign in.
   * - ``GITHUB_SECRET``
     - none
     - Client secret of the OAuth app. Required to sign in.
   * - ``GITHUB_SCOPE``
     - ``read:user``
     - Comma separated scopes requested at sign in. Private repositories need ``repo``; people can allow it later on *GitHub access*.
   * - ``SECRET_KEY``
     - generated
     - Django secret key. If empty, one is created in ``DATA_DIR/secret_key`` and reused.
   * - ``SALT_KEY``
     - generated
     - Encrypts the GitHub tokens in the database, with ``SECRET_KEY``. If empty, one is created in ``DATA_DIR/salt_key``. Changing either makes the stored tokens unreadable: keep ``./data``.
   * - ``CACHE_URL``
     - the database 1 of ``REDIS_URL``; without it files in ``DATA_DIR/cache``
     - The cache of the statistics (``django-cachalot``) and of what is kept until the data changes, shared by all processes, for example ``redis://redis:6379/1``. Redis drops the keys used least recently when it is full, so the notes of when each table was written, which every page reads, stay. The file cache holds 20000 entries; when it is full, it deletes a third of them by chance, also these notes, and then nothing stays kept until the data changes.
   * - ``CACHE_KEEP_DAYS``
     - ``90``
     - Repositories and people nobody looked at for so many days are deleted, once a day; their projects stay and read them again when needed. ``0`` keeps everything.
   * - ``DATABASE_MAX_MB``
     - ``1024`` (1 GB)
     - The size the database is kept below, in megabytes; ``0`` for no limit. When fetches added data and none runs, the size is checked; above the limit, the data used longest ago is deleted until it is 10 % below it, so the next fetches do not start it again, and the database is compacted once. The projects stay and read their data again when needed.
   * - ``DATABASE_MIN_AGE_HOURS``
     - ``24``
     - Data fetched or looked at in these hours is never deleted to save space. If only such data is left, the database stays bigger than ``DATABASE_MAX_MB``, the *Cache* page says so, and the size is checked again when the first data is old enough.
   * - ``CACHALOT_ENABLED``
     - ``true``
     - ``false`` turns the cache of the statistics off.
   * - ``DATABASE_URL``
     - ``sqlite:///data/db.sqlite3``
     - Any database address understood by `dj-database-url <https://github.com/django-commons/dj-database-url>`_, such as ``postgres://user:password@host/name``.
   * - ``DATA_DIR``
     - ``./data`` (``/app/data`` in Docker)
     - Directory of the SQLite file and the secret key.
   * - ``SITE_NAME``
     - none
     - The name of the site, such as in the subjects of the mails it sends (*[name] Please confirm your email address*): each start gives it to the first site of ``django.contrib.sites`` (``SITE_ID``). Empty keeps the name it has, ``example.com`` at first.
   * - ``ALLOWED_HOSTS``
     - ``*``
     - Comma separated host names. The health check of the container asks the site with the first of them, as Django refuses other hosts with 400.
   * - ``CSRF_TRUSTED_ORIGINS``
     - none
     - Comma separated origins like ``https://community.example.org``. Needed behind a TLS proxy.
   * - ``FETCH_CONCURRENCY``
     - ``4``
     - How many fetch jobs run at the same time.
   * - ``GITHUB_MAX_CONCURRENT``
     - ``20``
     - How many requests to GitHub the server sends at the same time, for all tokens together.
   * - ``AUTO_FETCH_STALE_HOURS``
     - ``24``
     - When a visitor who is not signed in opens the :doc:`page of replies <replies>`, or a badge of replies or suggestions is loaded, the repositories read longer ago than this are queued for one fetch of what changed; ``0`` never. The requests that come at the same time wait for the same short check of the database, which queues at most one fetch; then all show what is stored. No page waits for GitHub, and there is no fetch on a schedule.
   * - ``AUTO_FETCH_AFTER_MINUTES``
     - ``15``
     - When a signed-in person opens the :doc:`page of replies <replies>`, the repositories read longer ago than this are queued for a fetch of what changed. The page shows what is stored at once and its progress bar follows the fetch; no page waits for GitHub. Visitors who are not signed in and badges wait for ``AUTO_FETCH_STALE_HOURS``. The fetch uses the tokens of the owner of the project or the points others share, and is not queued when these have no points left. Repositories never read need the page *Fetch*.
   * - ``FETCH_WORKER``
     - ``internal`` (development), ``external-http-container`` (the image)
     - Where the fetch worker runs, see :ref:`worker-modes`: ``internal`` (a thread of the web process), ``external-http-container`` (a process of its own in the web container), ``external-separate-container`` (only the ``worker`` service of the compose file; the web container runs none), ``inline`` (in the request, for tests). Another value stops the start with an error.
   * - ``VISITOR_SUBMITS_PER_HOUR``, ``VISITOR_FETCHES_PER_HOUR``
     - ``10``, ``5``
     - How many repositories a visitor without an account may add, and how many fetches start, per address and hour. Visitors share the tokens people donated, so one visitor cannot use them all up. ``0`` for no limit. People with an account have no such limit. ``django-slow-bot-visitors`` counts them (in Redis, ``REDIS_URL``), in windows of an hour, per address behind the proxies of private networks.
   * - ``VISITOR_PAGES_PER_MINUTE``, ``VISITOR_PAGES_PER_HOUR``, ``VISITOR_DOWNLOADS_PER_HOUR``
     - ``60``, ``600``, ``10``
     - How many pages a visitor without an account may open per address and minute and per hour, and how many tables they may download per hour, see :ref:`crawlers-and-limits`. Charts, badges, polls of progress and the pages to sign in do not count. ``0`` for no limit. People with an account have no such limit. Addresses of private networks, such as ``172.20.0.5``, are not counted: they are those of proxies that do not name the visitor. The address is that behind the proxies of private networks, such as the nginx of the image and a proxy with TLS in the same Docker network. Over a limit the site answers 429 with the address it counted.
   * - ``CRAWLER_AGENTS``, ``LINK_PREVIEW_AGENTS``
     - ``bot|crawl|spider|slurp|indexer|scraper|archiver|scrapy``; the link previews of Facebook, X, Slack, Discord, LinkedIn, Telegram, WhatsApp, Mastodon, Bluesky, Reddit, Iframely and Matrix, and programs: curl, Wget, Python's ``requests``, ``httpx``, ``aiohttp`` and ``urllib``, Go
     - Regular expressions, ignoring case, of user agents. A crawler, which ``django-waf`` classifies as one or which matches the first, gets 403 for the pages ``robots.txt`` forbids, even if it does not read ``robots.txt``. The second passes: link previews and the programs that download the tables, which the limits count. ``""`` for none.
   * - ``REDIS_URL``
     - none; ``redis://redis:6379/0`` in ``docker-compose.yml``
     - Redis for the counts of the limits of visitors, shared by all processes, and for ``django-waf``. Without it, the limits count in the memory of the web process and ``django-waf`` is off. The compose file starts Redis in memory only (64 MB), on a network of its own without the internet. **About** shows whether the protection runs with Redis and whether Redis answers; the live check of the CI requires it (``LIVE_BOTS=redis``).
   * - ``LOAD_SLOW_PER_MINUTE``
     - ``10``
     - Heavy load: when a minute has so many answers that took ``LOAD_SLOW_SECONDS`` or longer, every visitor who is not signed in solves the puzzle of ``django-waf`` first, for ``LOAD_HOLD_SECONDS``, whoever they are; the puzzle says that the site is under heavy load. Who solved it goes on with its cookie, as long as the limits let them. Badges, charts, downloads and signing in are never held up, and people who are signed in pass. ``0`` turns it off; it needs ``REDIS_URL``. Against crawlers that use a new address for every request, which no limit per address stops.
   * - ``LOAD_SLOW_SECONDS``
     - ``5``
     - How many seconds an answer takes to count as slow for ``LOAD_SLOW_PER_MINUTE``.
   * - ``LOAD_HOLD_SECONDS``
     - ``600``
     - How many seconds the heavy load lasts after a minute with too many slow answers.
   * - ``DJANGO_WAF_ENABLED``
     - ``true`` (with ``REDIS_URL``)
     - ``django-waf``: rules that block or challenge addresses, networks and agents, scores of suspicious requests, and the detection of crawlers in its log. It sends visitors it doubts to a puzzle in JavaScript (``/waf/challenge/``) before pages, never before badges, charts, downloads and JSON. People who are signed in pass. ``false`` turns it off; the limits stay.
   * - ``DJANGO_WAF_RATE_LIMIT_BURST``, ``DJANGO_WAF_RATE_LIMIT_PER_MINUTE``, ``DJANGO_WAF_RATE_LIMIT_PER_5MIN``
     - ``50``, ``600``, ``2000``
     - Requests per address that ``django-waf`` allows to visitors without an account, of everything, also of charts and badges: per second, minute and 5 minutes. A page of statistics loads a dozen charts at once. Over them: *Too many requests in a short time* (429).
   * - ``DJANGO_WAF_SIGNING_KEY``
     - generated into ``DATA_DIR``
     - The key that signs the cookie of a solved challenge.
   * - ``DJANGO_WAF_LOG_RETENTION_DAYS``
     - ``7``
     - Days that ``django-waf`` keeps refused requests, with their addresses, in its log; the fetch worker deletes older ones.
   * - ``USER_MAX_ITEMS``
     - ``100000``
     - How many pull requests and issues the repositories of the projects of an account may hold; a fetch that would add more is refused. Administrators have no limit. ``0`` for no limit.
   * - ``ACCOUNT_EMAIL_VERIFICATION``
     - ``optional``
     - ``none``, ``optional`` or ``mandatory``: whether people must confirm their email address.
   * - ``EMAIL_HOST``, ``EMAIL_PORT``, ``EMAIL_HOST_USER``, ``EMAIL_HOST_PASSWORD``, ``DEFAULT_FROM_EMAIL``
     - none, ``587``, none, none, ``webmaster@localhost``
     - The mail server for confirmation and password mails. Without ``EMAIL_HOST`` mails are written to the log.
   * - ``EMAIL_USE_TLS``, ``EMAIL_USE_SSL``
     - from ``EMAIL_PORT``
     - How the connection to the mail server is encrypted. ``EMAIL_USE_TLS`` starts in plain text and switches with STARTTLS, as port 587 does; ``EMAIL_USE_SSL`` speaks TLS from the start, as port 465 does. Without them, port 465 uses ``EMAIL_USE_SSL`` and every other port ``EMAIL_USE_TLS``. Both ``true`` stops the start (``EmailEncryptionConflict`` in :doc:`errors`). ``EMAIL_USE_TLS=false`` without ``EMAIL_USE_SSL`` sends without encryption, for a mail server on the same machine. The wrong one for the port fails with ``SMTPServerDisconnected: Connection unexpectedly closed``.
   * - ``PRODUCTION``
     - ``true``
     - A site others can reach. The container does not start while a superuser has a default password (``admin``, ``password``, or their own name). Set ``PRODUCTION=false`` for local test sites only. This is not ``DEBUG``.
   * - ``DEFAULT_SUPERUSER``
     - none
     - ``email:password``, such as ``admin@example.com:a-long-password``: each start of the container creates this superuser, or gives it this password and the rights of a superuser again. It signs in with the email address, which is also its name. Another form stops the start with the error *Invalid superuser* (see :doc:`errors`). With ``PRODUCTION`` on, a default password stops the start.
   * - ``DEBUG``
     - off
     - ``1`` turns on debug mode and the Django Debug Toolbar (development only). Never in production.
   * - ``GITHUB_API``
     - ``https://api.github.com``
     - The API address, for GitHub Enterprise.
   * - ``NOMINATIM_URL``
     - ``https://nominatim.openstreetmap.org``
     - The search of OpenStreetMap that finds the places of locations GeoNames does not know, for the page **Countries** (see :doc:`../explanation/countries`). Only the fetch worker asks it, at most once a second, each location once; the pages never do. Empty never asks it: then GeoNames alone finds the places. Use your own Nominatim server for many locations, as the public one allows only light use.
   * - ``NOMINATIM_PER_FETCH``
     - ``100``
     - How many locations a fetch may ask Nominatim for. The others are asked for in later fetches.
   * - ``PRIVATE_REPOSITORIES``
     - ``false``
     - Private repositories are refused for now; ``true`` allows them.
   * - ``SOURCE_URL``, ``DOCS_URL``
     - ``https://github.com/PyCalendar/community-insights``, ``https://community-insights.readthedocs.io/en/latest/``
     - Where the code and the documentation of the running version are, for the links of the pages and the license; change them for a fork.
   * - ``PORT``
     - ``5000``
     - Port of gunicorn in the container.
   * - ``WORKERS``
     - ``1``
     - gunicorn worker processes. Each one starts with about 85 MB and grows to about 300 MB when it first shows statistics or charts, which load their libraries (matplotlib, pandas, scipy, lifelines, statsmodels); the fetch worker needs about 110 MB while it reads a large repository, such as the 1971 pull requests and issues of collective/icalendar. One worker with ``THREADS`` serves a small site. Measure a change with ``make benchmark`` (see :ref:`run-the-tests`).
   * - ``THREADS``
     - ``4``
     - gunicorn threads per worker.

The Docker image can use other databases only if the driver is installed in it; SQLite works out of the box.
