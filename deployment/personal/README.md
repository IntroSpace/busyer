# Busyer Personal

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
