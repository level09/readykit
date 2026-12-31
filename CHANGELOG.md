# Changelog

All notable ReadyKit changes are documented here.

## Unreleased

### Upgrade notes for existing apps

- The migration drops the `api_key` table, and downgrading does not bring the keys back. An app whose own code checks these keys keeps the `APIKey` model and leaves the migration out.

### Removed

- Workspace API keys: the page, its API routes and the `APIKey` model. Keys could be created and revoked, but no route accepted them.

## v1.10.2 (2026-12-28)

### Upgrade notes for existing apps

- ReadyKit no longer installs Pillow. An app that imports `PIL` adds `pillow` to its own dependencies.
- The logo in `static/img` is now `readykit.svg`. Templates of your own that show `enferno.svg` need the new name or your own logo.

### Security

- The vendored axios is 1.23.0, which includes the fix for GHSA-26pv-57r2-4g6r.
- Pillow is removed. ReadyKit never used it, and GHSA-rr9w-vmjp-9cg9 has no fixed release.

### Changed

- ReadyKit has its own logo. `static/img/readykit.svg` replaces `static/img/enferno.svg`, and the favicon and docs use it too.

### Fixed

- "Add User" on the admin Users page saves the email instead of failing with a server error, and says so when the email is missing or already in use.
- Editing a user on the admin Users page keeps their workspace roles and all their workspaces. Before, every role became `member` and workspaces past the first three were dropped.
- Promoting a user when several super admins exist returns the existing message instead of a server error.
- `flask add-role` no longer crashes on a role that does not exist, and `flask create` hides the password while you type it.

## v1.10.1 (2026-12-14)

### Upgrade notes for existing apps

- ReadyKit no longer depends on orjson. Code in your app that does `import orjson` switches to the standard library's `import json`, or adds `orjson` to your own dependencies.

### Security

- List endpoints serialize with the standard library's `json` instead of orjson. orjson 3.13.0, its latest release, has unfixed heap buffer overflows in `dumps()` (PYSEC-2026-4404, PYSEC-2026-4406) that user-entered text in a list response, such as names in the admin users list, can trigger.

## v1.10.0 (2026-12-08)

### Upgrade notes for existing apps

- Workspace admins add members by email only. `POST /api/workspace/<id>/members/add` takes `email`, an optional `name` and `role`, and ignores any `password`. A new address becomes an invite that the person claims by signing in with Google or GitHub using that address, so invites need at least one provider configured. With `MAIL_SERVER` set, the invite is emailed.
- Accounts that workspace admins created with a password before this release keep working. Review them if your app was public: the person who set the password can still sign in with it.

### Added

- Signed-in users can connect and disconnect Google and GitHub under Security settings. Disconnecting is refused when it would leave the user without a password or another provider.

### Security

- Workspace admins can no longer set passwords for the accounts they create. Anyone can become a workspace admin through OAuth sign-up, so a chosen password let them create a working account under someone else's email.

## v1.9.4 (2026-12-07)

### Upgrade notes for existing apps

- Google and GitHub sign-in no longer links to an existing account with the same email. A user whose account was created with a password signs in with that password. Accounts already linked to a provider are unaffected.

### Security

- OAuth sign-in no longer links to an existing account by email. A workspace admin could create a member account for any email address with a password they chose, and the owner of that address signing in with Google or GitHub would land in that account (GHSA-xwf6-c6gr-g939).
- OAuth sign-in refuses deactivated accounts, as password login already did.

## v1.9.3 (2026-12-06)

### Upgrade notes for existing apps

- Behind a reverse proxy, set `TRUSTED_PROXIES` to the number of proxies in front of the app (nginx is 1, a CDN in front of nginx makes 2). Without it, logged IP addresses are the proxy's. Docker Compose sets 1.
- Users with two-factor authentication enabled are now asked for it after Google or GitHub sign-in.
- A super admin can no longer delete or deactivate their own account. Another super admin can.

### Security

- Flask-Security-Too 5.9.4, which fixes GHSA-xmfm-chhh-ch9j (missing identity binding in two-factor setup and WebAuthn registration) and GHSA-9cff-vx96-fwpv (identity binding in WebAuthn two-factor).
- Google and GitHub sign-in goes through two-factor authentication when the user has it enabled. Before, it signed the user in without the second step.
- OAuth logins no longer take the client IP from `CF-Connecting-IP`, `X-Forwarded-For` or `X-Real-IP` headers that any client could send. Forwarded addresses are read only through the proxies counted in `TRUSTED_PROXIES`, for every login method.
- The session id is replaced on every login, so a session id planted before login cannot be reused.
- filelock, which only the `dev` extra installs through pre-commit, is locked at 4.3.3 for the advisories fixed in 4.3.0.

### Fixed

- A super admin could delete or deactivate their own account, leaving an app with no super admin.

## v1.9.2 (2026-11-17)

### Security

- dnspython is locked at 2.9.2 (GHSA-vvf4-9x63-8xvv).
- The locked dependencies are updated (sqlalchemy 2.1.9, psycopg 3.3.9, gunicorn 27.0.1, chargebee 3.32.0, email-validator 2.4.0, playwright 1.65.2).

## v1.9.1 (2026-11-11)

### Changed

- The Docker image runs Python 3.13.
- stripe 17.0.0 and gunicorn 27.0.0 are locked. Stripe objects no longer keep their API key when pickled, which ReadyKit never relied on. gunicorn rejects requests whose `Transfer-Encoding` does not end with `chunked`.
- celery stays at 5.6.3 and python-dateutil at 3.0.0: celery 5.7.0 pins python-dateutil 2.9.0.post0, and kombu 5.7.0 with celery 5.6.3 fails to start a Redis worker in the image (`No module named 'packaging'`).

## v1.9.0 (2026-11-11)

### Changed

- Vuetify 4.3.3 replaces 3.13.7, matching Enferno. Pages keep their look; body text now uses Vuetify's standard 87% emphasis where some headings were pure black.

### Upgrade notes for existing apps

- Typography classes are Material Design 3: `text-h4` is `text-headline-large`, `text-h5` is `text-headline-small`, `text-h6` is `text-title-large`, `text-subtitle-1` and `text-body-1` are `text-body-large`, `text-subtitle-2` is `text-label-large`, `text-body-2` is `text-body-medium` and `text-caption` is `text-body-small`. The old names no longer exist.
- `v-row` has no `align`, `justify` or `dense` props. Use classes (`class="align-center justify-center"`) and `density="compact"`.
- Vuetify's CSS is in cascade layers and its utility classes are no longer `!important`. Any unlayered rule beats every component style, and an inline `margin` or `padding` beats `mb-8`. Put element-level rules such as `a { }` in `@layer vuetify-core.reset`, as `app.css` does.
- Vuetify's reset no longer zeroes margins. `app.css` restores zero margins for headings, paragraphs and lists in the reset layer, so spacing still comes from utility classes.
- `layout.html` mounts Vue on a `<div id="app">` that wraps `<v-app>`, and the main area no longer centers its content vertically.

## v1.8.1 (2026-11-11)

### Security

- oauthlib is locked at 4.0.1 (GHSA-3jp2-3mrg-2vxc).
- Vendored axios 1.21.1, Vue 3.5.45 and Tabler icons 3.51.0, and the locked dependencies are updated (sqlalchemy 2.1.8, psycopg 3.3.8, wtforms 3.3.2, click 8.5.1, pytz 2026.6, chargebee 3.31.0).

## v1.8.0 (2026-10-28)

### Changed

- Icons are Tabler only, vendored at a pinned version in `enferno/static/tabler/` instead of loaded from the CDN at `@latest`. Vuetify's built-in icons (sort, pagination, checkboxes, dialogs) are mapped to Tabler in `static/js/config.js`, and the 5 MB Material Design Icons bundle is removed. Write icons as `ti-*`; `mdi-*` renders blank.
- `./vendor.sh` refreshes the vendored Vue, Vuetify, axios and Tabler files from their pinned versions. Vue 3.5.44, Vuetify 3.13.7 and axios 1.21.0, which fixes GHSA-m8m8-qj5v-23w3, GHSA-x97p-jq2g-jp4f and ten other axios advisories.

### Security

- Dependency minimums no longer allow versions with known vulnerabilities: flask 3.1.3, werkzeug 3.1.9, pillow 13.0.0, orjson 3.11.6, python-dotenv 1.2.2. The locked dependencies are updated too (flask-security-too 5.9.2, sqlalchemy 2.1.6, stripe 16.0.1, chargebee 3.30.0, python-dateutil 3.0.0).
- CI audits the locked dependencies for known vulnerabilities with `uv audit`.

## v1.7.4 (2026-10-18)

### Changed

- `AGENTS.md` is the single instruction file for every coding agent. Removed `.windsurfrules`, stopped ignoring `CLAUDE.md`, and added the guide links and the checks to run before work is reported as done. Claude Code reads `AGENTS.md` when a project has no `CLAUDE.md`.

## v1.7.3 (2026-10-14)

### Added

- `flask stripe-listen` forwards the Stripe events ReadyKit handles to the dev server with the app's `sk_test_` key, replacing the long `stripe listen` command in the guides.

### Changed

- The dev server runs on port 5050 (`FLASK_RUN_PORT` in `.flaskenv`) because macOS AirPlay Receiver holds port 5000. Set `FLASK_RUN_PORT=5000` in `.env` to keep the old port, for example for existing OAuth redirect URLs.

## v1.7.2 (2026-10-14)

### Fixed

- `flask` commands find the app when `.env` has no `FLASK_APP`, such as one written by Stripe Projects before setup runs. `FLASK_APP` now lives in a committed `.flaskenv`; a value in `.env` still takes precedence.

## v1.7.1 (2026-10-14)

### Fixed

- `./setup.sh` updates an existing `.env` in place instead of regenerating it: it adds missing secrets and mode settings and leaves every other line as written. A rerun no longer rotates the password salt and 2FA keys, which invalidated stored passwords and 2FA secrets, or resets billing and OAuth settings. Its SQLite default no longer hides a provisioned database, and `.env` and its backups are written owner-only.
- `checks.py --config` fails when the SQLite default overrides a provisioned `DATABASE_URL` or `NEON_POSTGRES_CONNECTION_STRING`.
- A workspace whose Pro subscription lapsed or is unpaid now shows "Restore Pro" in the sidebar instead of "Upgrade to Pro".
- The sign-in and registration pages show the Terms and Privacy notice only when `TERMS_URL` and `PRIVACY_URL` are set, instead of linking to `#`.

### Changed

- Read the database URL from `NEON_POSTGRES_CONNECTION_STRING`, the name Stripe Projects' Neon service writes, after `SQLALCHEMY_DATABASE_URI` and `DATABASE_URL`; `./setup.sh --yes` keeps it. The getting-started steps for Stripe Projects now add the Neon plan first. Verified against a live Projects account.
- Upgraded the GitHub Actions used in CI and deploys, and build the documentation on Node 22.

## v1.7.0 (2026-10-14)

### Security

- Require a verified Google or GitHub email before an OAuth sign-in links to an existing account by email or creates a new one. An unverified provider address could previously sign in as the ReadyKit user with that email. Accounts already linked to the provider still sign in.
- Saving a user in the admin editor with an empty password field no longer replaces that user's password. The editor and the add-member form also stop browsers from autofilling the signed-in admin's credentials.
- Upgraded Mako, oauthlib (4.0), urllib3, virtualenv, and Werkzeug, and the documentation site's Vue and source-map-js, for published advisories.
- Pinned the Fly.io deploy action to a release commit instead of its `master` branch.

### Changed

- Refined the interface: one page header and content width across app pages, outlined inputs and sentence-case buttons by default, quieter borders, neutral status chips, consistent sign-in and error pages, and accessible names on icon-only buttons.
- Upgraded to SQLAlchemy 2.1, which uses psycopg 3 for `postgresql://` URLs; `psycopg[binary]` replaces `psycopg2-binary`. Plain `postgresql://` and `postgres://` URLs keep working. Derived projects must change `postgresql+psycopg2://` URLs to `postgresql://`, replace `psycopg2` imports and exceptions with `psycopg`, and recheck any psycopg2-specific `connect_args`.
- Upgraded Flask-Security-Too to 5.9.1 and Stripe's Python library to 16.0, now the minimum versions. `nh3` replaces `bleach`, and login uses Flask-Security's default email mapper, which also validates the address.
- Browser journeys in `tests/e2e` (opt-in with `RUN_E2E=1`) cover hosted checkout, the billing portal, cancellation, a failed renewal and recovery on a Stripe test clock, and team member access against a Stripe sandbox.
- Test Python 3.14 in CI. Pre-commit hooks run the project's locked Ruff, now 0.17.

### Fixed

- Send workspaces with an unpaid or paused Pro subscription to the billing portal instead of starting a second subscription through checkout; workspace settings show the payment issue.
- On phones, the navigation drawer no longer opens over the page after sign-in.
- Store the Pro upgrade time in server-local time like other timestamps, so it no longer appears before the workspace's creation date.
- The billing success page no longer lists features ReadyKit does not provide, and the billing error page explains unconfirmed checkouts.
- Render styled 400 and 403 pages.
- Dialogs fit narrow screens, show the primary action as a filled button, and leave room for field hints and errors.
- Acknowledge billing events for customers not linked to a workspace instead of returning HTTP 500. Checkout already reconciles the plan when it links the customer, and other applications' customers on a shared Stripe or Chargebee account no longer fail delivery indefinitely.
- Link OAuth sign-ins to existing accounts case-insensitively, matching password login, instead of creating a duplicate user.
- Count workspace members without a deprecated SQLAlchemy subquery.

## v1.6.0 (2026-10-14)

### Added

- `flask stripe-setup` fills a reusable Pro price and the local `stripe listen` webhook secret from an `sk_test_` key.
- `./setup.sh --yes` runs without prompts and keeps a provisioned `DATABASE_URL` from the existing `.env`.

### Changed

- Enable Google and GitHub login when both OAuth credentials are set; `GOOGLE_AUTH_ENABLED` and `GITHUB_AUTH_ENABLED` are no longer read. Blank and sample placeholder credentials keep a provider off, so a fresh install passes `checks.py --config`. To turn off a configured provider, remove its credentials.
- Removed the unused `STRIPE_PUBLISHABLE_KEY` setting.
- Corrected billing route examples, model field sizes, Docker Compose startup, background task, and blueprint examples in the guides.
- Fall back to `DATABASE_URL` when `SQLALCHEMY_DATABASE_URI` is unset, accepting the `postgres://` scheme.

### Fixed

- Pass the webhook events that current Stripe CLI versions require to `stripe listen` in the billing and deployment guides.

## v1.5.1 (2026-09-26)

### Added

- Check configuration before app startup with `checks.py --config`; add `--billing` to check provider settings without contacting services.

### Security

- Stopped publishing the Postgres and Redis container ports to the host in Docker Compose.
- Removed the shared `verystrongpass` fallback for `DB_PASSWORD` and `REDIS_PASSWORD`; Compose now refuses to start when either is unset.
- Removed the duplicate plaintext `DB_PASSWORD` and `REDIS_PASSWORD` entries in `.env-sample` that overrode the values generated by `setup.sh`.
- Updated vendored Vue, Vuetify, and Axios browser assets.
- Removed obsolete Passlib, Flask-Script, and Setuptools compatibility packages.
- Updated Cryptography and the documentation dependency tree to patched versions.

Thanks to Ali Tanveer ([@alivirgo](https://github.com/alivirgo)) for privately
reporting the Docker Compose port and default password issues.

### Fixed

- Make billing webhook processing retry-safe and reconcile plans from current provider subscriptions.
- Return Stripe and Chargebee billing portal users to workspace settings instead of a missing page.
- Check the Docker Compose Celery worker through Redis instead of HTTP.
- Install Redis and Celery dependencies in the production Docker image.
- Reject unsupported Python versions during setup.
- Configure Redis sessions and local cookie security correctly during setup.
- Replace deprecated Flask-Security, Flask-Session, and Flask-Caching configuration.

### Changed

- Align authentication, team, deployment, and contributor guides with the current code and remove stale duplicated instructions.
- Use SQLite sessions for local setup by default; enable Redis and Celery with `./setup.sh --full` or Docker setup.
- Clarified workspace query scoping and added route tests for cross-workspace access and revoked membership.
- Removed `enferno.__version__`; `pyproject.toml` is the single source of truth.
- Applied `ruff format` to the four files that had drifted from it.
- Test Python 3.11, 3.12, and 3.13 in CI.
- Run Ruff, pytest, smoke checks, and a production container build in CI.
- Added contributor, security, issue, pull request, community, and roadmap guidance.
- Removed unused scaffold templates.

## v1.5.0 (2026-07-12)

### Added

- Alembic migrations through Flask-Migrate.
- Baseline schema revision.
- Automatic migration stamping for databases created with `flask create-db`.

## v1.1.0 (2026-01-31)

### Added

- API key management.
- Profile and combined security settings pages.

### Changed

- Simplified the application shell, sidebar, authentication pages, and workspace
  settings.

## v1.0.0 (2026-01-28)

- Initial ReadyKit release with multi-tenant workspaces, hosted billing through
  Stripe or Chargebee, authentication, and team management.

ReadyKit is built on Enferno. Earlier framework history remains available in the
Git repository.
