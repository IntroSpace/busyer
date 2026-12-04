# Busyer Enterprise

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
