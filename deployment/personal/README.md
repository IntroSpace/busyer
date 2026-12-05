# Busyer Personal 2026.1.1

Requires Docker Engine and Docker Compose. Published images target `linux/amd64`.

Extract this archive into a directory and run these commands from that directory:

```bash
docker compose pull
docker compose up -d --wait
```

Open <http://127.0.0.1:8040>. No account is needed. SQLite data is stored in the
`busyer-personal_busyer_data` Docker volume and survives container recreation.

To use another port:

```bash
BUSYER_PUBLIC_PORT=8045 docker compose up -d --wait
```

Stop without deleting data:

```bash
docker compose down
```

The application binds to localhost. Use an authenticating proxy or VPN for remote
access. Do not remove the data volume when upgrading. Back up your data first.
See <https://github.com/IntroSpace/busyer> for documentation and source code.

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

Keep the original Compose directory/project and volume name. If `BUSYER_VERSION`
is explicitly set in `.env`, update it to `2026.1.1` before pulling. Back up before upgrading:

```bash
docker compose stop app
docker cp busyer-personal-app-1:/data/busyer.db ./busyer-before-2026.1.1.db
docker compose pull
docker compose up -d --wait
```

The new image runs the additive migrations at startup. Existing records and schedules
are preserved. Never use `down -v` on the working installation. For rollback, restore
the database backup and use the matching old image version together.


## Website screenshots

The 2026.1.1 images include Chromium. The application stores a page screenshot
near its heading, with space above it, and shows it in the item panel. Existing
links can be refreshed from the item details. Set `BUSYER_CAPTURE_SCREENSHOTS=false`
to keep only metadata previews; `BUSYER_FETCH_METADATA=false` disables both.
Screenshots are processed without website scripts or login cookies, so some
JavaScript-only or authenticated sites cannot be rendered. A failed refresh keeps
the previous image. Database backups include these images.
