# AGENTS.md

Context for AI agents working with ReadyKit, a Flask SaaS template with multi-tenant workspaces.

## Stack

- **Backend**: Flask 3.1, SQLAlchemy 2.x, Flask-Security-Too
- **Frontend**: Vue 3 + Vuetify 4 (no build step, loaded from static/)
- **Database**: PostgreSQL (production), SQLite (dev)
- **Auth**: Email/password, OAuth (Google, GitHub), 2FA, WebAuthn
- **Billing**: Stripe or Chargebee (via `BILLING_PROVIDER` env var)
- **Package Manager**: uv

## Commands

```bash
./setup.sh                    # First-time setup
./setup.sh --full             # Optional Redis sessions and Celery
./setup.sh --yes              # No prompts; keeps a provisioned DATABASE_URL
uv run python checks.py --config  # Offline configuration checks before app startup
uv run python checks.py --config --billing  # Include billing settings
uv run flask create-db        # Initialize database (stamps migrations head)
uv run flask install          # Create admin user
uv run flask stripe-setup     # Fill Stripe Pro price and local webhook secret
uv run flask stripe-listen    # Forward Stripe test webhooks to the dev server
uv run flask mail-test --to you@example.com  # Send a test email with the current settings
uv run flask run              # Dev server on :5050 (.flaskenv)
uv run flask db migrate -m "" # Draft migration from model changes
uv run flask db upgrade       # Apply pending migrations
uv run ruff check --fix .     # Lint
uv run ruff format .          # Format
docker compose up --build     # Production stack
```

## Database Migrations

Schema changes use Alembic (Flask-Migrate). Autogenerate is a draft generator,
not a source of truth: always review and hand-edit the generated revision
before applying it. Complex changes (data backfills, column renames) should be
written by hand in the revision file.

```bash
uv run flask db migrate -m "add status to workspace"  # Draft
# Review migrations/versions/<revision>.py, adjust
uv run flask db upgrade                               # Apply
```

Fresh databases: `create-db` builds the schema and stamps head automatically.
Databases that predate migrations: run `uv run flask db stamp head` once.

## Project Structure

```
enferno/
├── app.py              # Application factory
├── settings.py         # Single Config class (env-based)
├── extensions.py       # Flask extensions (db, cache, mail, session)
├── public/views.py     # Landing and OAuth account flow
├── portal/views.py     # Dashboard, workspace routes (authenticated)
├── user/
│   ├── views.py        # Superadmin CMS (user management)
│   └── models.py       # User, Workspace, Membership, etc.
├── api/webhooks.py     # Stripe/Chargebee webhooks
├── services/
│   ├── workspace.py    # Multi-tenant: WorkspaceService, require_workspace_access
│   ├── billing.py      # HostedBilling, requires_pro_plan
│   └── auth.py         # Superadmin authorization decorators
├── static/js/config.js # Vue config with custom delimiters
└── templates/          # All Jinja2 templates (single directory)
```

## Critical: Vue Delimiters

Uses `${` `}` for Vue (not `{{ }}`):

```html
<!-- Vue expressions -->
<v-card-title>${ user.name }</v-card-title>

<!-- Jinja (server-side) -->
{% if current_user.is_authenticated %}
```

## Vue App Pattern

```html
{% extends 'layout.html' %}

{% block content %}
<v-container>
    <h1>${ title }</h1>
</v-container>
{% endblock %}

{% block js %}
<script>
const {createApp} = Vue;
const {createVuetify} = Vuetify;
const vuetify = createVuetify(config.vuetifyConfig);

const app = createApp({
    mixins: [layoutMixin],  // Required: provides drawer, isMobile
    delimiters: config.delimiters,  // Required: ${ }
    data() {
        return {
            title: 'Page Title',
            items: []
        };
    },
    methods: {
        async loadData() {
            const response = await axios.get('/api/items');
            this.items = response.data.items;
        }
    },
    mounted() {
        this.loadData();
    }
});

app.use(vuetify).mount('#app');
</script>
{% endblock %}
```

## SQLAlchemy 2.x Queries

Use statement-based queries, not legacy `.query`:

```python
from enferno.extensions import db

# Select
stmt = db.select(User).where(User.active == True)
users = db.session.scalars(stmt).all()

# Single item
user = db.session.get(User, user_id)

# Pagination
query = db.select(User)
pagination = db.paginate(query, page=page, per_page=per_page)

# Update
stmt = db.update(User).where(User.id == user_id).values(active=False)
db.session.execute(stmt)
db.session.commit()
```

## Multi-Tenant Workspaces

All business data belongs to a workspace. Use `WorkspaceScoped` mixin:

The mixin filters only its query helpers. Ordinary SQLAlchemy queries need an
explicit workspace filter; the foreign key does not provide row-level isolation.

```python
from enferno.services.workspace import WorkspaceScoped
from enferno.extensions import db


class Invoice(db.Model, WorkspaceScoped):
    id = db.Column(db.Integer, primary_key=True)
    workspace_id = db.Column(db.Integer, db.ForeignKey("workspace.id"), nullable=False)


# Query within current workspace
invoices = Invoice.for_current_workspace()
invoice = Invoice.get_by_id(invoice_id)
```

### Route Protection

```python
from enferno.services.workspace import require_workspace_access
from flask import g


@portal.get("/workspace/<int:workspace_id>/data/")
@require_workspace_access("member")  # or "admin"
def view_data(workspace_id):
    # g.current_workspace and g.user_workspace_role are set
    return render_template("data.html", workspace=g.current_workspace)
```

### WorkspaceService

```python
from enferno.services.workspace import WorkspaceService

WorkspaceService.create_workspace(name="Acme", owner_user=user)
WorkspaceService.add_member(workspace_id, user, role="member")
WorkspaceService.remove_member(workspace_id, user_id)
WorkspaceService.update_member_role(workspace_id, user_id, "admin")
```

## Billing

Hosted checkout only (no custom UI):

```python
from enferno.services.billing import HostedBilling, requires_pro_plan

# Upgrade
session = HostedBilling.create_upgrade_session(
    workspace_id=ws.id, user_email=user.email, base_url=request.host_url
)
return redirect(session.url)

# Portal (manage subscription)
session = HostedBilling.create_portal_session(
    customer_id=workspace.billing_customer_id,
    workspace_id=workspace.id,
    base_url=request.host_url,
)
return redirect(session.url)


# Gate pro features
@require_workspace_access("member")
@requires_pro_plan
def pro_feature(workspace_id):
    pass
```

## API Pattern

```python
@api.get("/api/workspace/<int:workspace_id>/items")
@require_workspace_access("member")
def get_items(workspace_id):
    page = request.args.get("page", 1, type=int)
    query = db.select(Item).where(Item.workspace_id == g.current_workspace.id)
    pagination = db.paginate(query, page=page, per_page=25)
    return jsonify(
        {"items": [i.to_dict() for i in pagination.items], "total": pagination.total}
    )


@api.post("/api/workspace/<int:workspace_id>/items/<int:item_id>")
@require_workspace_access("admin")
def update_item(workspace_id, item_id):
    item = Item.get_by_id(item_id)  # Item inherits WorkspaceScoped
    if not item:
        return jsonify({"error": "Not found"}), 404
    item.name = request.get_json()["name"]  # Only update permitted fields
    db.session.commit()
    return jsonify({"message": "Updated", "data": item.to_dict()})
```

## Blueprint Protection

```python
# Require auth for all routes in blueprint
@portal.before_request
@auth_required("session")
def before_request():
    pass


# Superadmin only (user management CMS)
@bp_user.before_request
@auth_required("session")
def before_request():
    if not current_user.is_superadmin:
        abort(403)
```

## Security

- Local setup uses SQLAlchemy sessions; Redis and Celery require the full setup.
- Email self-registration and email password recovery are disabled in `Config`.
- New OAuth accounts receive a workspace; CLI-created accounts do not.
- Superadmin access uses `User.is_superadmin`, not a role named `superadmin`.
- Always use `@require_workspace_access()` on workspace routes
- Never query business data without workspace scope
- Webhook signature verification required (STRIPE_WEBHOOK_SECRET or Chargebee auth)
- `requires_pro_plan` must come AFTER `require_workspace_access`
- Read client addresses from `request.remote_addr` only. `TRUSTED_PROXIES` sets how many proxies may forward one; never read `X-Forwarded-For`, `X-Real-IP` or `CF-Connecting-IP` directly
- A login path outside Flask-Security's own views must call `two_factor_plugins.tf_enter` before `login_user`, as `oauth_logged_in` does
- Superadmin views must refuse a change that removes the acting user's own access

## Upstream: Enferno

ReadyKit is built on [Enferno](https://github.com/level09/enferno) and does not
merge from it. Before each release, read Enferno's CHANGELOG since the last sync
and port the Security and Fixed entries that apply; features are optional. Record
the new sync point here.

Last synced: Enferno v15.0.1 (2026-12-05), in ReadyKit v1.9.3. Not ported on
purpose: OAuth still links to an existing account with the same verified email.

## Code Style

- Python 3.11+, 88-char lines, double quotes
- Modern SQLAlchemy (`db.select()`, not `.query`)
- Ruff for linting/formatting
- Before reporting work as done, run `uv run ruff check .` and `uv run python checks.py` and fix what fails
- Tests run inside the fixture's app context, so Flask-Login's cached user in `g` survives between test client requests. After signing in through the client, call `g.pop("_login_user", None)`
- A security fix ships with a test that fails without it; run the test against the unfixed code once to prove it
- Conventional commit messages about the change; stage files selectively (never `git add .`)
- No tool attribution or co-author trailers in commits

## Guides

- [Setup](docs/getting-started.md)
- [Authentication](docs/authentication.md)
- [Workspaces](docs/workspaces.md)
- [Billing](docs/billing.md)
- [Tests and contributions](CONTRIBUTING.md)
- [Release changes](CHANGELOG.md) and [remaining work](docs/roadmap.md)

## Key Files

- `enferno/services/workspace.py` - Multi-tenant core
- `enferno/services/billing.py` - Stripe/Chargebee
- `enferno/user/models.py` - User, Workspace, Membership
- `enferno/static/js/config.js` - Vue delimiters and theme
- `enferno/templates/layout.html` - Base template with app shell
