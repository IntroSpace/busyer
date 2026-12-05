# Busyer

[Русский](README.md) · **English**

**2026.1.1 — compact lists, a practical item panel, and website screenshots.**

A small workspace for links, notes, ideas, and tasks. Save something worth returning
to, estimate how much time it needs, add an available time window, and decide what
to work on.

Busyer is a web application. The interface is currently in Russian. It needs no
separate frontend build or cloud service accounts. Data stays in your installation;
fetching previews requires access to public websites.

![Busyer Personal library with saved resources and tasks, search, priorities, and time estimates](docs/screenshots/library.jpg)

**Save → set aside time → come back and act.** Save a Python documentation page
with a note about why it matters, then schedule 25 minutes for a small experiment.

<details>
<summary><strong>Day plan: available windows and activities</strong></summary>

An evening window gives you 90 minutes: 25 for reading and 45 for a personal task.
Fill the remaining time manually or use automatic activity selection.

![Busyer day plan with scheduled activities, remaining time, and automatic selection](docs/screenshots/day-plan.jpg)

</details>

<details>
<summary><strong>Item details: context and a next step</strong></summary>

Keep the link, the reason to revisit it, and the result you want together.
Schedule time, edit, complete, or archive the item from the same page.

![Busyer item details with a saved link, context, estimated duration, and actions](docs/screenshots/item-details.jpg)

![Editing an item directly in the Busyer panel](docs/screenshots/panel-editor.jpg)

![Website screenshot positioned near its heading with space above it](docs/screenshots/site-preview.jpg)

</details>

<details>
<summary><strong>Projects and shared collections with individual progress</strong></summary>

![Personal Busyer project with a goal and related items](docs/screenshots/project.jpg)

![Enterprise collection with a member's individual progress](docs/screenshots/collection.jpg)

</details>

<details>
<summary><strong>Rediscover forgotten findings</strong></summary>

![Rediscovery with snoozing, scheduling, and archiving](docs/screenshots/revisit.jpg)

</details>

<details>
<summary><strong>Capture pages from your browser</strong></summary>

![Bookmarklet setup for capturing page URLs and selected text](docs/screenshots/browser-capture.jpg)

</details>

*The screenshots above show Personal and Enterprise 2026.1.1 with sample data. Sample tasks describe personal plans,
not features already implemented in the application. The interface is in Russian.*

## On the current branch · unreleased

Use a [source build](#build-docker-images-from-source) to try these features.
Published 2026.1.1 images do not contain them yet.

- **Task checklists:** a compact progress summary with editable steps and completion marks.
- **Small next actions:** estimate a private next step so a large task can fit a short
  “Have time” session; the calendar reserves the step’s duration.
- **Personal position marker:** keep a timestamp, page or lesson as a short private note.
- **Ctrl/Cmd+K:** search accessible items, projects and actions using the keyboard.
  [Usage guide, in Russian](docs/task-tools.md).
- **Material → task:** create a practical task from a link, note, or idea. The task
  keeps a link to its source; the material lists related tasks you can access.
  Links never grant access to another person's private items.
- **Resume where you stopped:** personal work notes and a next step are available
  in the item panel and focus view. Colleagues and administrators cannot read them
  through the interface. Save explicitly or with Ctrl/Cmd+Enter; version checks prevent
  a second tab from overwriting newer notes.
- **Some time available:** choose 10–480 minutes and reading, practice, or organizing.
  Up to three suitable items are suggested. Activity defaults follow the item type
  and can be overridden in item settings. Starting uses an available window or creates
  a new one, checking overlaps and rounding the start to the next minute.
- **Focus view:** a gently shaded page in your chosen theme with one item, its source, context, and work notes.
  The optional timer starts hidden. One session can be active per user; leaving the page
  does not finish it. Finishing saves a note snapshot without completing the item.
  A linked calendar activity that has started can optionally be completed as well.
- **Appearance:** open Settings at the bottom of the menu and choose System, Light, or Dark
  (the interface labels are in Russian). System is the default and follows device changes.
  A manual choice applies immediately, stays in this browser, and updates other open tabs.
  It is a device preference rather than an account setting; if storage is blocked,
  the choice lasts until the page reloads.

- **Make it yours:** customize menu visibility and order, the landing page, list density
  and fields, new-item defaults, revisit intervals, focus view, and keyboard shortcuts.
  Live previews show the result before saving. Personal choices are stored in the database;
  preview fetching and revisits are installation-wide features controlled by the Personal
  owner or an Enterprise administrator. [Settings guide (Russian)](docs/preferences.md).

Work-note drafts stay in this browser for up to 7 days, separately by user, item,
and tab; Enterprise sign-out clears them. Saved notes and session history live in
the database. Additive migrations follow 2026.1.1; back up before updating.

<details>
<summary><strong>Available time and focus view</strong></summary>

![Choose an activity for the time available](docs/screenshots/available-time.jpg)

![A quiet focus view with work notes and a next step](docs/screenshots/focus-mode.jpg)

</details>

<details>
<summary><strong>Dark theme and workspace settings</strong></summary>

![Library and item panel in the dark theme](docs/screenshots/library-dark.jpg)

![Theme, density, and a live record preview](docs/screenshots/settings-dark.jpg)

![Menu order and navigation preview](docs/screenshots/settings-navigation.jpg)

![Focus view preferences and preview](docs/screenshots/settings-focus.jpg)

</details>

<details>
<summary><strong>Task steps, personal position and quick search · current branch</strong></summary>

![Task checklist and personal position](docs/screenshots/task-checklist.jpg)

![Find items and projects with Ctrl/Cmd+K](docs/screenshots/command-palette.jpg)

![A small next action offered for available time](docs/screenshots/next-action.jpg)

</details>

## New in 2026.1.1

Use a source build to try changes before the container images are published.

- Compact rows in the library and projects. Click a title to open its context,
  page screenshot, and actions in a panel; close it to restore the full list.
- The panel becomes a modal on narrow screens. Regular item links still work
  without JavaScript.
- Additional item settings, project creation, and new time windows open on demand.
- Website screenshots replace page descriptions in the list. The renderer aims for
  96 px above the heading, adjusted for sticky navigation, where the page layout
  and scroll range allow it. Images are
  stored in the database and appear after background processing. Styles load concurrently;
  incomplete styling does not replace the previous screenshot. After updating Busyer,
  use the refresh button below a preview to regenerate an older screenshot.
- Click a screenshot to enlarge it inside Busyer. Close it with the close button,
  a backdrop click, or Escape; the item panel and list position stay in place.

- Edit items directly in the panel. Validation keeps your input; a version check prevents
  overwriting a more recent edit.
- Previous/next buttons and ArrowUp/ArrowDown navigate the current result page. Arrow keys
  retain their normal behavior in input fields. N also works on the Russian layout (Т).
  Shortcuts do not add a focus outline; Tab navigation keeps its visible focus. N / Т
  also works while viewing an item, and is disabled in editors, capture forms, account
  and administration pages, and over help or screenshot dialogs. Escape leaves editing
  for the same item's view; another press closes the panel. Local drafts keep unsaved input.
- Drag the panel's left edge to resize it. Double-click to reset; a focused divider supports
  Left/Right, Home, and End. The browser remembers the width.
- An Undo button stays available for 15 seconds after archiving. It restores the previous
  state and bookings together, provided the released schedule has not changed.
- Screenshot dates, retry, and error details live in one quiet line below the image.
- Unsaved item forms offer to restore a local draft when browser storage is available,
  kept for up to 7 days per user and item.
  Saving or signing out of Enterprise clears it. Drafts stay on this browser and device.

Source installation with screenshot support:

```bash
uv sync --locked --extra screenshots
uv run --extra screenshots playwright install chromium --only-shell
```

Minimal Linux systems may also need
`uv run --extra screenshots playwright install-deps chromium`.
Run the application with `uv run --extra screenshots busyer run --reload`
and your database configuration. Set `BUSYER_CAPTURE_SCREENSHOTS=false` to keep
metadata fetching without Chromium, or `BUSYER_FETCH_METADATA=false` to disable
all outgoing preview requests. Source-built Docker images include Chromium.
See [operations](docs/operations.md) for limits and troubleshooting.

## New in 2026.1.0

- **Projects:** group resources, ideas, notes, and tasks around a goal; track progress,
  edit the description, and archive the project without deleting its items.
- **Rediscovery:** up to three items not opened for 14 days. Opening postpones the
  next review; snooze until a chosen date or archive what is no longer relevant.
- **Browser capture:** drag the bookmarklet from the browser capture page to your
  bookmarks bar. Confirm the URL, title, and selection before saving. Enterprise
  preserves the draft across sign-in in the same tab. Manual capture: `/capture`.
- **Link previews:** public page titles, descriptions, and covers load in the background.
  Custom titles and notes are preserved. Covers are cached in the database and served
  with access checks. Set `BUSYER_FETCH_METADATA=false` to disable outbound fetching.
- **Enterprise collections:** create a shared project with your shared items. Each
  member has individual progress and scheduling; shared item state is unaffected.
  Administrators can also access personal company projects.

An item can belong to one project by the same author. Project visibility is chosen
at creation and cannot be changed. Item visibility can be edited in Enterprise;
remove an item from its shared collection before making it personal.
Shared collections accept only shared items and list them in the order added.

## Features

- Four item types: links, notes, ideas, and tasks.
- Create, view, edit, complete, archive, and restore items.
- Search titles and text; filter by type and state; browse paginated results.
- Estimated duration, priority, and optional task due date.
- Available time windows with manual scheduling and automatic activity selection.
- Checks for overlaps, item access, available time, and duplicate bookings.
- Completed session history. Completing a session and completing an item are separate actions.
- Duplicate link detection that preserves the original context.
- Two editions sharing the same application code: **Personal** and **Enterprise**.

| | Personal | Enterprise |
|---|---|---|
| Intended use | One person | One company on its own infrastructure |
| Login and profiles | None | Separate accounts with usernames and passwords |
| Items and schedule | A single personal workspace | Personal items, a shared library, and an individual schedule for each user |
| Administration | None | Members, roles, account deactivation, password resets, and item curation |
| Audit log | Stored in the database | Recent events visible in the administration interface |
| Default Docker database | SQLite in a dedicated volume | PostgreSQL in a dedicated volume |

**In Enterprise, a personal item is accessible to its author and company administrators.**
Regular members cannot read other members' personal items. Shared items can be
modified by their author or an administrator. The interface also explains this policy.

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
`/api/v1/projects` manages projects;
`PUT /api/v1/projects/{project_id}/progress/{item_id}` sets individual progress.
`/api/v1/resources` also supports saved links. In Enterprise, the API requires an
active session; writes additionally require the session's `X-CSRF-Token` from
the current HTML form.

## GitHub and releases

Pushes to `main` and pull requests run CI. A `v2026.1.1` tag runs checks,
publishes Personal and Enterprise images to GHCR, and prepares a draft release
with installation bundles. The repository owner publishes the draft after review.
No manually configured token secret is needed. See the [release guide](docs/releasing.md).

## Upgrading from 2026.0.1 and 2026.1.0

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
