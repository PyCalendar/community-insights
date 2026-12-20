=====
URLs
=====

.. list-table::
   :header-rows: 1

   * - Address
     - Page
   * - ``/dashboard/``
     - projects, adding projects, your repositories
   * - ``/s/<scope>/``
     - overview: the numbers of pull requests, issues and contributors
   * - ``/s/<scope>/response-times/``
     - the response times: charts, tables of the statistics, and trends
   * - ``/s/<scope>/trends/``
     - issues and pull requests opened, closed and merged, contributions and new contributors, next to the time before, with a statistical trend; ``?by=day``, ``week``, ``month`` or ``year`` chooses the bars of the charts, see :doc:`../explanation/trends`
   * - ``/s/<scope>/reviews/``
     - the reviews of pull requests by collaborators and by others, their kinds, a statistical trend, and the reviews until merged; ``?by=`` chooses the bars, see :doc:`../explanation/reviews`
   * - ``/s/<scope>/suggestions/``
     - the code suggestions of the pull requests, grouped by pull request; ``status`` (``unknown``, ``open``, ``applied``), ``state`` (``open``, ``closed``, ``merged``) and ``filtered=1`` choose what is shown, ``page`` the page, see :doc:`../explanation/suggestions`
   * - ``/s/<scope>/suggestions/<owner>~<name>/<number>/``
     - the suggestions of one pull request, with its badge; ``number=1`` shows the badge that starts with ``PR #12``
   * - ``/s/<scope>/people/<login>/suggestions/``
     - the suggestions on the pull requests of a person
   * - ``/s/<scope>/badges/<login>/``
     - the badges of a person: replies and suggestions, with their code
   * - ``/s/<scope>/countries/``
     - a map of the world with the countries of the contributors; ``#country=DE`` shows a country below the map, see :doc:`../explanation/countries`
   * - ``/s/<scope>/languages/``
     - an estimate of the languages of the contributors from their countries, see :doc:`../explanation/countries`
   * - ``/s/<scope>/badges/``
     - the builder of the badge of the response time, and where the badges of replies are
   * - ``/s/<scope>/contributors/``
     - contributors table; ``q``, ``class`` and ``sort`` filter it
   * - ``/s/<scope>/people/<login>/``
     - one person: their numbers, contributions per month, hours of the day, weekday and hour heat map; the comments and reviews at the top count all of them, as the chart does, and *on items of others* names the part that ``comments_total`` counts
   * - ``/s/<scope>/people/<login>/items/``
     - the pull requests and issues of one person; ``kind`` is ``pr``, ``issue`` or nothing for both, ``state`` filters
   * - ``/s/<scope>/replies/``
     - whether the authors of pull requests answered the feedback, see :doc:`replies`
   * - ``/s/<scope>/replies/<login>/``
     - the replies of one person: all their pull requests, those without a reply first, and their badge
   * - ``/s/<scope>/replies/<login>/badge/``
     - the badge of the replies of a person, with the code to copy; ``format=png`` shows it as PNG
   * - ``/s/<scope>/chart/<chart>.svg``
     - a chart as SVG; ``.json`` gives its data for Chart.js, ``theme`` is ``light`` or ``dark``
   * - ``/s/<scope>/share/<chart>/``
     - the code to share a chart; ``from`` is the page it links to
   * - ``/documents/<id>/``
     - a file made in the background: its progress (``progress.json``, the state of the page for htmx) and its download (``download/``)
   * - ``/messages/``
     - the messages of the account, such as that a file is ready
   * - ``/s/<scope>/fetch/``
     - estimate and start reading from GitHub
   * - ``/s/<scope>/data/<table>.csv``
     - the data behind the statistics, also ``.json``, ``.parquet`` and ``.ods``, see :doc:`../how-to/verify`
   * - ``/s/<scope>/progress.json``
     - how complete the data is, as JSON; for htmx (the header ``HX-Request``) the progress bar of the page
   * - ``/dashboard/downloads/``
     - running and queued fetches
   * - ``/dashboard/github/``
     - the linked GitHub account, the tokens and the settings of fetches
   * - ``/dashboard/profile/``
     - email addresses, password, the linked GitHub account and the tokens, see :doc:`../how-to/profile`
   * - ``/dashboard/classes/``
     - classes of people
   * - ``/dashboard/cache/``
     - cached repositories from the oldest use
   * - ``/badge/<token>.svg``
     - the badge of the response time, see :ref:`response-time-badges`; also ``.png`` and ``.json``; ``/badge/s/<scope>.svg`` for public repositories
   * - ``/badge/<token>/replies/<login>.svg``
     - the badge of the replies of a person, see :ref:`reply-badges`; also ``.png`` and ``.json``; ``/badge/s/<scope>/replies/<login>.svg`` for public repositories
   * - ``/health/``
     - the health of the database and the cache, for the health check of the container; ``Accept: application/json`` answers JSON
   * - ``/favicon.ico``
     - leads to the icon of the site
   * - ``/robots.txt``
     - the rules for crawlers, see :ref:`crawlers`

The ``<scope>`` is a project number, several joined by ``-`` (``1-3``) or ``all``: these need a sign in. Or public repositories for everybody: ``owner~name``, several joined by ``+``, or ``owner`` for all known public repositories of an owner. The public address is preferred: when all repositories of the projects are public, a page read at ``/s/1/...`` leads to the same page at ``/s/owner~name/...``, with the same parameters, for everybody, and the links of the dashboard use it. Only projects with a private repository keep their number in the address. Forms sent to a project are answered where they were sent. ``/explore/`` lists the public repositories; ``/badge/s/<scope>.svg`` is the badge of a public scope. Times are shown in the time zone of the browser, which sends it in the cookie ``tz``. Every statistics page takes the time range ``since``, ``until`` or ``last``, and ``classes``: the ids of the classes of people to use, see :ref:`shared-statistics`.

.. _crawlers:

Crawlers
========

The pages for people are computed from the database on each request, and each statistic links to hundreds of people: a crawler that follows every link asks for thousands of slow pages. ``/robots.txt`` (the file ``static/robots.txt``) allows the start page, ``/explore/``, ``/about/`` and the badges, and disallows the statistics under ``/s/``, the accounts, the dashboard, the admin and the forms. In the container, nginx serves it from the static files, so crawlers get it at once, also when the site is busy. Crawlers that ignore ``robots.txt`` are not stopped by it.
