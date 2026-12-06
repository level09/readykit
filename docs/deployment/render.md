# Render Deployment

`render.yaml` is a Blueprint for one free web service. It runs `flask db upgrade`
before `gunicorn`, so the schema is created and migrated on every start. It does
not start Redis or a Celery worker; sessions use the database.

## Database

The Blueprint does not create a database. Free Render Postgres expires 30 days
after creation and is deleted after a 14-day grace period, which takes the app
down with it (see [Render's free plan limits](https://render.com/docs/free),
checked 2026-12-06). Use one of these:

- A PostgreSQL database from another provider. Copy its connection URI and keep
  the TLS options the provider requires.
- A paid Render Postgres database. Use its internal connection string.
- A free Render Postgres database, for a trial of up to 30 days.

ReadyKit reads `SQLALCHEMY_DATABASE_URI` first and falls back to `DATABASE_URL`,
rewriting a `postgres://` scheme to `postgresql://`.

## Setup

1. Open the [Render Dashboard](https://dashboard.render.com) and select New, then
   Blueprint.
2. Connect your repository. Render reads `render.yaml`.
3. Enter the database connection URI when prompted for `DATABASE_URL`.
4. Apply the Blueprint.

Render generates `SECRET_KEY`, `SECURITY_PASSWORD_SALT`, and
`SECURITY_TOTP_SECRETS`. Add OAuth, billing, and mail settings under the
service's Environment tab.

Render prompts for `DATABASE_URL` only when the Blueprint is first applied. To
change it later, edit it under Environment.

## Deploying

The Blueprint sets `autoDeployTrigger: "off"`. Deploy from the service page with
Manual Deploy, or set the trigger to `commit` to deploy on every push.

## Create Admin User

Free web services have no shell. Run the command on your machine against the
same database:

```bash
DATABASE_URL="postgresql://..." uv run flask install
```

Use the external connection string for a Render database. Remove
`SQLALCHEMY_DATABASE_URI` from your local `.env` for this command, because it
takes precedence over `DATABASE_URL`.

## Free Plan Limits

- The service stops after 15 minutes without traffic. The next request takes
  about a minute.
- The filesystem is not kept between restarts. Do not use SQLite.
- Outbound ports 25, 465, and 587 are blocked. Use a mail provider with an HTTP
  API or another port.

## Troubleshooting

**`could not translate host name`**: the database in `DATABASE_URL` or
`SQLALCHEMY_DATABASE_URI` no longer exists. An expired free Render database is
the usual cause.

**Build fails on the Python version**: `PYTHON_VERSION` in `render.yaml` must be
a full version such as `3.13.5`.
