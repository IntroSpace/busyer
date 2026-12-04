# Развёртывание и данные

## Образы

В `deployment/Dockerfile` используется [multi-stage сборка Docker](https://docs.docker.com/build/building/multi-stage/): одна стадия установки зависимостей по `uv.lock`, общий runtime и две финальные цели: `personal` и `enterprise`.

```bash
docker build -f deployment/Dockerfile --target personal -t busyer:2026.1.0-personal .
docker build -f deployment/Dockerfile --target enterprise -t busyer:2026.1.0-enterprise .
```

Каталоги редакций содержат Compose и настройки установки. Исполняемый код в образах одинаковый. Контейнер запускается от непривилегированного пользователя, с корневой файловой системой только для чтения; запись доступна в том данных Personal и временном `/tmp`.

Основные `compose.yaml` скачивают готовые образы из `ghcr.io/introspace/busyer`.
Версию можно выбрать через `BUSYER_VERSION`, другой адрес образа — через `BUSYER_IMAGE`.
Первая опубликованная сборка предназначена для `linux/amd64`.
Для локальной сборки добавь вторым файлом соответствующий `compose.build.yaml`,
как показано в README. Данные и настройки редакции остаются в основном Compose.

## Настройки

| Переменная | Назначение |
|---|---|
| `BUSYER_FETCH_METADATA` | `true` — фоновые превью публичных ссылок; `false` — без запросов к сайтам |
| `BUSYER_EDITION` | `personal` или `enterprise` |
| `BUSYER_DATABASE_URL` | SQLAlchemy DSN; Enterprise требует PostgreSQL |
| `BUSYER_ALLOWED_HOSTS` | JSON-массив явных доменов; `*` запрещён |
| `BUSYER_TIMEZONE` | Зона личного пространства / начальная зона новых аккаунтов |
| `BUSYER_HOST`, `BUSYER_PORT` | Адрес и порт процесса; в контейнере `0.0.0.0:8040` |
| `BUSYER_SECURE_COOKIES` | `true` при доступе через HTTPS |
| `BUSYER_SESSION_HOURS` | Срок корпоративной сессии; по умолчанию 72 часа |

`.env` — локальные настройки, не часть образа. Настоящие пароли не должны попадать в Git. В Enterprise DSN собирается Compose из PostgreSQL-пароля; используй hex-пароль без специальных символов URL.

`/health` проверяет доступность БД и схему. Для Personal также требуется подготовленный технический владелец. Миграции не запускаются из ASGI-приложения: в разработке используй `init-db`, в Enterprise это отдельный сервис `migrate`.

## Обновление

Для 2026.1.0 добавлены миграции поверх 2026.0.1. Записи, ссылки и расписание
сохраняются. Начальная миграция не меняется. Не меняй имя Compose-проекта и томов.
Обновление копии старой БД проверяется отдельным тестом на SQLite и PostgreSQL.


Сначала сделай резервную копию и укажи нужный `BUSYER_VERSION` в `.env` установки.
Затем скачай образы. Для Enterprise явно выполни миграции перед новым приложением:

```bash
docker compose --env-file deployment/enterprise/.env -f deployment/enterprise/compose.yaml pull
docker compose --env-file deployment/enterprise/.env -f deployment/enterprise/compose.yaml stop app
docker compose --env-file deployment/enterprise/.env -f deployment/enterprise/compose.yaml run --rm migrate
docker compose --env-file deployment/enterprise/.env -f deployment/enterprise/compose.yaml up -d --wait
```

Для Personal останови контейнер, сделай копию SQLite, выполни `pull` и `up -d --wait`.
Стартовая команда применит миграции. Не удаляй том с данными при обновлении.

## Резервная копия Personal

Останови приложение, чтобы копия SQLite была согласованной. Команды приведены для стандартного имени Compose-проекта:

```bash
docker compose -f deployment/personal/compose.yaml stop app
docker cp busyer-personal-app-1:/data/busyer.db ./busyer-backup.db
docker compose -f deployment/personal/compose.yaml start app
```

Для восстановления останови приложение, скопируй сохранённую БД в `/data/busyer.db`, сохрани владельца файла UID 10001 и запусти приложение. Проверь восстановление на отдельной установке до использования этой процедуры в работе.

## Резервная копия Enterprise

```bash
docker compose --env-file deployment/enterprise/.env -f deployment/enterprise/compose.yaml exec -T db pg_dump -U busyer -d busyer -Fc > busyer-backup.dump
```

Храни копию отдельно от хоста и проверь восстановление через `pg_restore` в отдельную пустую базу. Дамп содержит пользовательские записи и хеши паролей, поэтому доступ к нему должен быть ограничен.

Первый выпуск содержит одну начальную миграцию `2026_0_1`, которая создаёт всю схему.
Она рассчитана на пустую базу. Её откат до `base` удаляет таблицы, поэтому для возврата
рабочей установки используй согласованную резервную копию и соответствующую версию кода.

## HTTPS-прокси

Внешний прокси должен передавать исходный `Host` и корректный `X-Forwarded-Proto`. Настрой доверенные прокси Uvicorn через `FORWARDED_ALLOW_IPS`, ограничив их адресами своего прокси. Добавь домен в `BUSYER_ALLOWED_HOSTS` и включи Secure cookies. Иначе проверка Origin или отправка сессионной cookie будет работать неправильно.

Внутри компании также нужны регулярные копии, ограничение частоты входа, мониторинг `/health` и обслуживание PostgreSQL. SSO, MFA, LDAP и сложные политики хранения данных не входят в этот MVP.

## Где какие данные

- Корневой `compose.yaml`: БД разработки, Compose-проект `busyer-dev`, том `busyer-dev_busyer_db`.
- Personal Compose: собственный том `busyer-personal_busyer_data`.
- Enterprise Compose: собственный том `busyer-enterprise_busyer_db`.
- Тесты PostgreSQL: временные схемы `test_<uuid>` в указанной тестовой БД.

Не используй `down -v` для рабочей установки, если хочешь сохранить данные. Разные редакции должны иметь разные тома и разные Compose-проекты.

## Превью и исходящий доступ

Загрузка выполняется после сохранения в фоновой задаче процесса: отдельный worker
не требуется. До и после сети используются разные короткие транзакции. При сбое
или перезапуске запись сохраняется; повторить можно кнопкой «Обновить превью».
Очередь не является долговечной, автоматических повторов после перезапуска нет.

Разрешены только публичные HTTP(S)-адреса на стандартных портах. Проверяются все
DNS-ответы и каждое перенаправление; TCP-соединение использует проверенный IP,
HTTPS проверяет сертификат исходного имени. Системные proxy-переменные не используются.
Ограничения: 6 секунд на превью, до 256 КиБ HTML для чтения заголовка страницы,
384 КиБ на обложку, до двух параллельных загрузок. Поддерживаются PNG, JPEG и WebP.
Обложки хранятся в БД и включаются в её резервную копию.

Для изолированной сети установи `BUSYER_FETCH_METADATA=false` в `.env` Compose.
В личной установке передай этот файл через `--env-file`, если запускаешь из другой
папки. Ручные заголовки, заметки и захват ссылок продолжат работать без сети.
Не открывай внутренние адреса для загрузчика: ограничение намеренно сохраняется
и в Enterprise.
