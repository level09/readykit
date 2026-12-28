# Introduction

ReadyKit is a production-ready Flask SaaS template that gives you everything you need to build and ship a multi-tenant SaaS application. Instead of spending weeks setting up authentication, billing, and team management, you can focus on building your actual product.

Built on the [Enferno framework](https://github.com/level09/enferno), ReadyKit adds the essential SaaS features that every subscription business needs.

## Key Features

### Multi-Tenant Workspaces

Workspaces group each customer's business data. Protected routes check membership,
and workspace query helpers filter records. New features must use both protections;
ordinary SQLAlchemy queries are not automatically scoped.

- Automatic workspace creation for new OAuth accounts
- Workspace-scoped data models
- Session-based workspace context
- Non-superadmins with one workspace skip workspace selection

### Subscription Billing

Stripe or Chargebee - your choice. Hosted pages, no custom checkout UI to maintain.

- Hosted checkout for upgrades
- Customer portal for subscription management
- Webhook handlers for plan changes
- Free and Pro plan support out of the box

### Team Collaboration

Workspace admins invite people by email and assign roles. A new address
becomes an invite that the person claims by signing in with Google or GitHub, and it is
emailed when `MAIL_SERVER` is set.

- Admin and Member roles
- Member management UI
- Owner protection (can't be removed or demoted)

### Authentication

Comprehensive auth system with modern security features.

- Email/password with Argon2 hashing
- OAuth (Google, GitHub)
- Two-factor authentication (TOTP)
- WebAuthn/Passkeys support

### Modern Stack

- **Backend**: Python 3.11+, Flask 3.1, SQLAlchemy 2.1, psycopg 3
- **Frontend**: Vue 3, Vuetify 4 (Material Design)
- **Database**: PostgreSQL (production), SQLite (development)
- **Sessions**: SQLAlchemy by default, Redis with the full setup
- **Task Queue**: Optional Celery with Redis
- **Deployment**: Docker Compose ready

## Documentation

| Section | Description |
|---------|-------------|
| [Quick Start](/getting-started) | Get up and running in 5 minutes |
| [Workspaces](/workspaces) | Multi-tenant architecture guide |
| [Billing](/billing) | Stripe/Chargebee integration and plans |
| [Teams](/teams) | Member management and roles |

## Who is ReadyKit For?

- **Solo developers** building their first SaaS
- **Startups** that need to ship fast without reinventing the wheel
- **Agencies** looking for a solid foundation for client projects
- **Teams** that want a battle-tested Flask architecture

## Source Code

The source code is available on [GitHub](https://github.com/level09/readykit).
