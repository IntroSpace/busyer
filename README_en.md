# Busyer

[Русский](README.md) · **English**

**2026.2.0 — save what matters, find time, and focus on one thing.**

Busyer is a self-hosted workspace for links, notes, ideas, and tasks. Save materials
with context, group them into projects, and return when you have time.
It is a web application; the interface is currently in Russian.

![Busyer 2026.2.0 library](docs/screenshots/library.jpg)

## What you can do

- **Save and find:** links with website screenshots, notes, ideas, and tasks;
  search, filters, priorities, due dates, archiving, and browser capture via bookmarklet.
- **Make time:** add available windows, schedule manually or select activities
  automatically. Available time suggests up to three items by duration and activity.
- **Move large tasks forward:** create a task from a material, add a checklist,
  and give your next small action its own duration. A ten-minute step can be offered
  even when the whole task takes two hours.
- **Keep your place:** personal work notes, a next step, and a simple text position
  such as a timestamp, page, lesson, or reminder.
- **Focus on one thing:** a gently shaded view with context, notes, an optional timer,
  and session history. Finishing a session does not complete the task.
- **Build projects:** personal projects and shared Enterprise collections with individual
  progress; rediscovery brings older saved items back to your attention.
- **Make it yours:** System / Light / Dark, menu order, landing page, density,
  visible fields, new-item defaults, rediscovery, focus view, and keyboard shortcuts.
  Live previews show the result before saving where useful.
- **Use the keyboard:** Ctrl/Cmd+K finds items, projects, and actions; Up/Down switches
  items in the panel, and N/Т adds an item. Creation and item navigation can be reassigned.

Only the application and database are required. No separate frontend build or
cloud accounts are needed. Selection is deterministic, without AI; outbound
requests are only needed for website previews and can be disabled.

## Screenshots

<details>
<summary><strong>Materials, task steps, and quick search</strong></summary>

![Material in the library panel](docs/screenshots/item-details.jpg)

![Editing without leaving the list](docs/screenshots/panel-editor.jpg)

![Checklist, personal position, and next step](docs/screenshots/task-checklist.jpg)

![Find items and projects with Ctrl/Cmd+K](docs/screenshots/command-palette.jpg)

</details>

<details>
<summary><strong>Planning and quiet work</strong></summary>

![Day plan with available windows](docs/screenshots/day-plan.jpg)

![Select an activity for available time](docs/screenshots/available-time.jpg)

![A small next action from a larger task](docs/screenshots/next-action.jpg)

![Gently shaded focus view](docs/screenshots/focus-mode.jpg)

</details>

<details>
<summary><strong>Themes and settings with live previews</strong></summary>

![Library in the dark theme](docs/screenshots/library-dark.jpg)

![Appearance and a live row preview](docs/screenshots/settings-dark.jpg)

![Menu order and landing page](docs/screenshots/settings-navigation.jpg)

![Focus view preferences](docs/screenshots/settings-focus.jpg)

</details>

<details>
<summary><strong>Projects, rediscovery, and browser capture</strong></summary>

![Personal project](docs/screenshots/project.jpg)

![Enterprise collection with individual progress](docs/screenshots/collection.jpg)

![Rediscover saved items](docs/screenshots/revisit.jpg)

![Bookmarklet setup](docs/screenshots/browser-capture.jpg)

</details>

All interface screenshots show **2026.2.0** with sample data. Sample tasks describe
personal plans rather than features promised by Busyer.

[2026.2.0 release notes](docs/releases/2026.2.0.md#english) ·
[Steps, positions, and quick search (Russian)](docs/task-tools.md) ·
[Settings guide (Russian)](docs/preferences.md) · [Changelog (Russian)](CHANGELOG.md)

## Personal and Enterprise

| | Personal | Enterprise |
|---|---|---|
| Intended use | One person | One company on its own infrastructure |
| Login | No accounts | Separate accounts with usernames and passwords |
| Items and schedule | One personal workspace | Personal items, a shared library, individual schedules |
| Administration | None | Members, roles, deactivation, password resets, item curation |
| Audit log | Stored in the database | Recent events visible in administration |
| Default Docker database | SQLite in a dedicated volume | PostgreSQL in a dedicated volume |

**Personal Enterprise items are accessible to their author and company administrators.**
Members cannot read colleagues' personal items. Shared items and their checklists
can be changed by the author or an administrator. **Work notes, next actions, and
positions are private:** colleagues and administrators cannot read them through
the interface. Operators with direct database or backup access can read stored data.

## Run Personal with Docker

Release images are downloaded from GHCR and target `linux/amd64`.
To run your changes, use the source build described below.

From the repository root:

```bash
docker compose -f deployment/personal/compose.yaml pull
docker compose -f deployment/personal/compose.yaml up -d --wait
```

Open <http://127.0.0.1:8040>. No login is required. Database migrations run before
startup. Data is stored in the `busyer-personal_busyer_data` volume and survives
container recreation.

If local development already uses that port:

```bash
BUSYER_PUBLIC_PORT=8045 docker compose -f deployment/personal/compose.yaml up -d --wait
```

Stop the application without removing its data:

```bash
docker compose -f deployment/personal/compose.yaml down
```

Personal binds to the loopback interface only. For remote access, use a VPN or an
authenticating reverse proxy. Choose Enterprise for multiple users.

## Run Enterprise

```bash
cp deployment/enterprise/.env.example deployment/enterprise/.env
```

Set `POSTGRES_PASSWORD` in `deployment/enterprise/.env`. For example, generate a
password with `openssl rand -hex 32`. Compose will refuse to start with an empty
password. Keep `BUSYER_SECURE_COOKIES=false` for an initial HTTP check on localhost.

```bash
docker compose --env-file deployment/enterprise/.env -f deployment/enterprise/compose.yaml pull
docker compose --env-file deployment/enterprise/.env -f deployment/enterprise/compose.yaml up -d --wait
```

An operator creates the first administrator; there is no public registration page:

```bash
docker compose --env-file deployment/enterprise/.env -f deployment/enterprise/compose.yaml exec app busyer create-admin --username admin --name "Administrator"
```

The command prompts for a password without displaying it. Passwords must contain
12–128 characters. Open <http://127.0.0.1:8050>. Create subsequent accounts through
the administration interface. Once an active administrator exists, the initial
bootstrap command cannot create another one.

For deployment, configure your HTTPS reverse proxy or Ingress, add the domain to
`BUSYER_ALLOWED_HOSTS`, set `BUSYER_SECURE_COOKIES=true`, and configure backups and
rate limiting for `/login`. PostgreSQL is not exposed on the host. A separate
`migrate` service applies the schema before the application starts.

This edition serves **one company per installation**. It is not a shared SaaS
service with multiple organizations in one database.

## Build Docker images from source

To run your changes without publishing images, add `compose.build.yaml`:

```bash
docker compose -f deployment/personal/compose.yaml -f deployment/personal/compose.build.yaml up -d --build --wait
```

For Enterprise, prepare `.env` as described above first:

```bash
docker compose --env-file deployment/enterprise/.env -f deployment/enterprise/compose.yaml -f deployment/enterprise/compose.build.yaml up -d --build --wait
```

## Local development

Requires Python 3.13+, uv, and Docker for PostgreSQL.

```bash
uv sync --locked --extra screenshots
uv run --extra screenshots playwright install chromium --only-shell
cp .env.example .env
docker compose up -d --wait db
uv run --extra screenshots busyer init-db
uv run --extra screenshots busyer run --reload
```

The root `compose.yaml` starts only the development database at
`127.0.0.1:55432`. It is independent of the installations under `deployment/`.
Local development defaults to Personal with PostgreSQL so that development can
exercise the same SQL backend as Enterprise.

To work without Docker:

```bash
mkdir -p .local
BUSYER_DATABASE_URL=sqlite:///.local/busyer.db uv run --extra screenshots busyer init-db
BUSYER_DATABASE_URL=sqlite:///.local/busyer.db uv run --extra screenshots busyer run --reload
```

Add sample links explicitly:

```bash
uv run --extra screenshots busyer seed-demo
```

Running the command again does not create duplicates. Demo data is not loaded
into Enterprise.

## Project structure

```text
src/busyer/
├── app.py                  # application assembly and edition selection
├── manage.py               # startup, migrations, initial administrator
├── core/
│   ├── config.py           # settings and edition constraints
│   ├── database.py         # SQLAlchemy Base and engine
│   ├── time.py             # UTC and local-time validation
│   ├── errors.py           # application rule errors
│   └── audit.py            # event log without item contents
├── modules/
│   ├── projects/           # projects, shared collections, individual progress
│   ├── revisits/           # rediscovery and snoozing
│   ├── capture/            # bookmarklet and confirmation form
│   ├── previews/           # bounded HTTP client and preview cache
│   ├── accounts/           # users, passwords, server-side sessions
│   ├── library/            # items, search, read and write permissions
│   ├── checklists/         # task steps, shared progress, version checks
│   ├── preferences/        # personal preferences and installation feature policies
│   ├── focus/              # personal sessions, work notes, and quick start
│   ├── planning/           # available windows, sessions, activity selection
│   └── administration/     # user administration and audit views
├── web/
│   ├── dependencies.py     # one transaction per request, current user
│   ├── views.py            # templates, CSRF, formatting
│   ├── routes.py           # health check and links API
│   ├── templates/          # Jinja2 pages and forms
│   └── static/             # plain CSS, JavaScript, and SVG
├── migrations/             # shared Alembic history for both editions
└── models.py               # model registry for Alembic

deployment/
├── Dockerfile              # shared image stages; personal / enterprise targets
├── personal/               # release Compose, source build override, installation guide
└── enterprise/             # company app, migrations, PostgreSQL, source build override
```

Domain modules group models, schemas, services, and routes by responsibility.
Business rules live in services; HTTP handling and forms live in routers.
Both editions use the same business logic. Shared settings and database
connections live in `core/`; domain code lives in `modules/`.

## Version and database schema

The Python distribution, import package, and command are all named `busyer`.
The version is defined in `pyproject.toml`; the application and CLI read it from
the installed package metadata:

```bash
uv run --extra screenshots busyer --version
```

Release 2026.0.1 contains one initial migration, `2026_0_1_initial.py`, which
creates the Busyer schema for that release. Prototype migration history is not included.
Even the first release needs a reproducible database setup. Add future schema
changes as separate migrations; do not rewrite the initial migration after
publication. Version 2026.1.0 adds separate migrations for projects, review dates,
and previews while preserving existing items and schedules.
Version 2026.1.1 adds separate website screenshot and archive undo migrations.
Version 2026.2.0 adds material links, private notes and sessions, preferences,
checklists, small actions, and positions. The schema head is `focus_goal_duration`.

Further documentation is currently in Russian:
[architecture and extension guidelines](docs/architecture.md),
[deployment and backups](docs/operations.md), [release notes](CHANGELOG.md), and
[the GitHub release guide](docs/releasing.md).

## Checks and API

```bash
uv run pytest -q
```

Keyboard shortcut contexts use the built-in Node.js 22+ test runner:

```bash
node --test tests/frontend/*.test.cjs
```

No npm dependencies are needed. CI runs these checks as well.

Real Chromium rendering tests use local test responses without contacting external
websites. After installing the browser as described above, run:

```bash
BUSYER_TEST_SCREENSHOTS=1 uv run --locked --extra screenshots pytest -q tests/test_screenshots.py
```

By default, Python tests exercise Personal on SQLite. Enterprise scenarios run against
PostgreSQL:

```bash
BUSYER_TEST_DATABASE_URL=postgresql+psycopg://busyer:busyer@127.0.0.1:55432/busyer uv run pytest -q
```

Each PostgreSQL test creates a separate `test_<uuid>` schema and removes only
that schema. Application tables and data are not modified. Enterprise tests are
skipped when no PostgreSQL test database is configured.

API documentation is available at `/docs`. Main endpoints:
`/api/v1/items`, `/api/v1/windows`, and `/api/v1/bookings`.
`/api/v1/commands` searches items, projects, and actions;
`/api/v1/projects` manages projects;
`PUT /api/v1/projects/{project_id}/progress/{item_id}` sets individual progress.
`/api/v1/resources` also supports saved links. In Enterprise, the API requires an
active session; writes additionally require the session's `X-CSRF-Token` from
the current HTML form.

## GitHub and releases

Pushes to `main` and pull requests run CI. A `v2026.2.0` tag runs checks,
publishes Personal and Enterprise images to GHCR, and prepares a draft release
with installation bundles. The repository owner publishes the draft after review.
No manually configured token secret is needed. See the [release guide](docs/releasing.md).

## Upgrading from previous releases

Back up first and follow the [upgrade procedure](docs/operations.md#обновление).
Keep the existing Compose project and volume names. Personal migrates on startup;
Enterprise runs migrations separately before starting the new application.

Preview jobs run in-process without a durable queue. If interrupted by a restart,
use the refresh button on the item page. Fetching requires direct access to public
sites and does not use system HTTP proxies. Some sites block bookmarklets through
CSP; use the manual capture form in that case.

## MVP scope

File attachments, recurring tasks, notifications, external calendar synchronization,
SSO/LDAP, and separate teams within a company are not implemented yet. Item text
is plain text, without a Markdown editor. Automatic selection uses a deterministic
algorithm, without AI or external requests.

Changing an item's estimated duration does not move existing bookings: cancel
the session and schedule it again. Archiving or completing an item removes its
unfinished sessions from the schedule. Completed sessions remain in history.

## License

Busyer is distributed under the [Apache License 2.0](LICENSE). It permits personal
and commercial use, modification, and redistribution, including proprietary
modifications, and includes an explicit patent grant from contributors.

When redistributing, retain the license and applicable attribution notices,
including [NOTICE](NOTICE), and mark modified files as changed.
