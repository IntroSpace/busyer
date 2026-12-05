# Busyer Enterprise 2026.2.0

Requires Docker Engine and Docker Compose. Published images target `linux/amd64`.

Extract this archive into a directory. From that directory:

```bash
cp .env.example .env
openssl rand -hex 32
```

Put the generated password into `POSTGRES_PASSWORD` in `.env`. Keep
`BUSYER_SECURE_COOKIES=false` for an initial HTTP check on localhost.

```bash
docker compose --env-file .env pull
docker compose --env-file .env up -d --wait
docker compose --env-file .env exec app busyer create-admin --username admin --name "Administrator"
```

The final command asks for an administrator password without displaying it.
Open <http://127.0.0.1:8050>. Create further accounts in the administration interface.
Each installation serves one company. Personal items are visible to their author
and company administrators; schedules belong to individual users.

Before deployment, configure your HTTPS proxy, `BUSYER_ALLOWED_HOSTS`,
`BUSYER_SECURE_COOKIES=true`, backups, and login rate limits.
PostgreSQL is not exposed on the host. A separate service applies migrations
before the application starts.

To stop without removing data:

```bash
docker compose --env-file .env down
```

Do not remove the `busyer-enterprise_busyer_db` Docker volume when upgrading.
See <https://github.com/IntroSpace/busyer> for deployment and backup documentation.

## Link previews

Public page titles, descriptions, and covers load in the background. Set
`BUSYER_FETCH_METADATA=false` in the Compose environment file to disable outbound
fetching. Direct access to public HTTP(S) sites is required; system proxies are not
used. Private addresses and nonstandard ports are blocked. Covers are cached in
the database. Saving an item works even when a preview cannot be fetched.

Projects and browser capture are available from the sidebar. Drag the capture
bookmarklet to your bookmarks bar, then confirm each page in the capture form.
Some sites block bookmarklets through CSP; use manual capture instead.

## Upgrade from an earlier release

Keep the existing `.env`, Compose project name, and database volume. Set
`BUSYER_VERSION=2026.2.0` in `.env` before pulling if it is explicitly configured.
Stop writes before taking the upgrade backup:

```bash
docker compose --env-file .env stop app
docker compose --env-file .env exec -T db pg_dump -U busyer -d busyer -Fc > busyer-before-2026.2.0.dump
docker compose --env-file .env pull
docker compose --env-file .env run --rm migrate
docker compose --env-file .env up -d --wait
```

New migrations preserve records and schedules. Restore the backup and use the
matching old image for rollback. Shared projects have individual member progress;
admins can also access personal company projects.


## Website screenshots

The 2026.2.0 images include Chromium. The application stores a page screenshot
near its heading, with space above it, and shows it in the item panel. Existing
links can be refreshed from the item details. Set `BUSYER_CAPTURE_SCREENSHOTS=false`
to keep only metadata previews; `BUSYER_FETCH_METADATA=false` disables both.
Screenshots are processed without website scripts or login cookies, so some
JavaScript-only or authenticated sites cannot be rendered. A failed refresh keeps
the previous image. Database backups include these images.
