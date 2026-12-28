<a href="https://readykit.dev">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/public/logo/dark.svg">
    <img src="docs/public/logo/light.svg" alt="ReadyKit" width="300">
  </picture>
</a>

**The open-source Flask framework for SaaS.** Team workspaces, Stripe or Chargebee billing, and sign-in with two-factor and passkeys. Tested, documented, and ready for you or your coding agent to build on.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Checks](https://github.com/level09/readykit/actions/workflows/checks.yml/badge.svg)](https://github.com/level09/readykit/actions/workflows/checks.yml)
[![Documentation](https://github.com/level09/readykit/actions/workflows/docs.yml/badge.svg)](https://github.com/level09/readykit/actions/workflows/docs.yml)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)

**[Website](https://readykit.dev)** · **[Documentation](https://level09.github.io/readykit/)** · **[Demo Video](https://readykit.dev/#demo)** · **[Changelog](CHANGELOG.md)**

---

[![Watch a coding agent build a Pro-only page on ReadyKit](https://readykit.dev/assets/video/readykit-demo.jpg)](https://readykit.dev/#demo)

---

## What's Included

- **Workspaces** - Models scoped to a workspace, with access checks and query helpers
- **Billing** - Stripe or Chargebee, hosted checkout and customer portal, webhooks that survive retries and late events
- **Sign-in** - Google and GitHub, email and password, two-factor (TOTP), passkeys, connected accounts
- **Teams** - Email invites, admin and member roles, workspace API keys
- **Admin** - User management and an activity log
- **Modern stack** - Flask 3.1, Vue 3, Vuetify 4, PostgreSQL, Redis
- **Production** - Docker Compose, Celery background jobs, Alembic migrations

### Workspace Flow

New OAuth accounts receive a workspace. Non-superadmins with one workspace skip
the selection screen. Team, API key, and settings pages remain available according
to the user's role. Superadmins manage workspaces from the dashboard.

---

## Quick Start

Paste this into Claude Code, Codex, Cursor or any coding agent:

```
Set up github.com/level09/readykit in this folder and follow its AGENTS.md.
Then build: a Projects page in each workspace, for Pro workspaces only.
Run checks.py when you're done and show me the result.
```

Or by hand:

```bash
# 1. Clone and setup
git clone https://github.com/level09/readykit.git
cd readykit
./setup.sh

# 2. Run
uv run python checks.py --config
uv run flask create-db
uv run flask install
uv run flask run

# 3. Optional: Stripe test billing (set STRIPE_SECRET_KEY=sk_test_... in .env first)
uv run flask stripe-setup     # Creates the Pro price and local webhook secret
uv run flask stripe-listen    # Forward test webhooks (separate terminal)
```

Visit http://localhost:5050 and sign in with the admin credentials from `flask install`.
Google or GitHub login appears once its client ID and secret are set in `.env`.

Local setup uses SQLite for data and sessions; Redis is not required. Use
`./setup.sh --full` for Redis sessions and Celery, or select Docker during setup
for the full production stack. See the [setup guide](docs/getting-started.md).

---

## Production Deploy

**Cloud Platforms:**

| Platform | Guide |
|----------|-------|
| Fly.io | [Setup Guide](docs/deployment/fly.md) |
| Railway | [Setup Guide](docs/deployment/railway.md) |

The platform guides cover PostgreSQL, Redis, and deployment workflows. Deployment
workflows run manually unless you enable their push triggers. Check provider
pricing for your chosen resources.

**Docker Compose** - Self-hosted:
```bash
./setup.sh  # Select Docker; review .env before starting
docker compose up --build
```

Includes PostgreSQL, Redis, Nginx, Celery.

**VPS Deploy** - One command for Ubuntu (Hetzner, DigitalOcean, etc.):
```bash
curl -sSL https://raw.githubusercontent.com/level09/ignite/main/ignite.sh | sudo DOMAIN=your-domain.com REPO=level09/readykit bash
```

Handles Caddy (auto SSL), Python 3.13, Redis, systemd. See [Ignite](https://github.com/level09/ignite).

---

## Customize

ReadyKit handles auth, billing, workspaces, and teams. You add your product features.

Example - workspace-scoped model:
```python
from enferno.extensions import db
from flask import render_template
from enferno.services.workspace import WorkspaceScoped, require_workspace_access


class Invoice(db.Model, WorkspaceScoped):
    id = db.Column(db.Integer, primary_key=True)
    workspace_id = db.Column(db.Integer, db.ForeignKey("workspace.id"), nullable=False)
    # your fields here


@app.get("/workspace/<int:workspace_id>/invoices/")
@require_workspace_access("member")
def invoices(workspace_id):
    invoices = Invoice.for_current_workspace()
    return render_template("invoices.html", invoices=invoices)
```

The decorator checks membership; `for_current_workspace()` and `get_by_id()`
filter records to the selected workspace. Ordinary SQLAlchemy queries are not
automatically filtered. Use these helpers or an explicit `workspace_id` filter
for every query on workspace data. See the [workspace guide](docs/workspaces.md).

### Database Migrations

Schema changes are managed with Alembic. Autogenerate drafts the migration;
review and edit it before applying:

```bash
uv run flask db migrate -m "add invoice table"   # Draft from model changes
# Review migrations/versions/<revision>.py
uv run flask db upgrade                          # Apply
```

`create-db` stamps fresh databases automatically. Databases created before
migrations existed need `uv run flask db stamp head` once.

---

## AI-Assisted Development

[`AGENTS.md`](AGENTS.md) is the one instruction file every coding agent reads: the stack, the commands, the workspace and billing rules, and the checks to run before work is reported as done. [docs/agents.md](docs/agents.md) has prompts and patterns.

```bash
uv run python checks.py    # The app's own checks
uv run pytest              # Billing, workspace isolation, sign-in and admin tests
```

CI runs the tests on Python 3.11 to 3.14, for Stripe and for Chargebee.

---

## Community

Questions and showcases belong in [GitHub Discussions](https://github.com/level09/readykit/discussions).
Reproducible bugs and scoped work belong in [GitHub Issues](https://github.com/level09/readykit/issues).
See [CONTRIBUTING.md](CONTRIBUTING.md) and the [roadmap](docs/roadmap.md) before opening a pull request.

---

## License

MIT. Build and sell products freely; keep the license notice with copies of the source.

Built on [Enferno](https://enferno.io).
