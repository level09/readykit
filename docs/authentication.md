# Authentication

User authentication and security in ReadyKit.

## Overview

ReadyKit uses Flask-Security-Too for authentication and Flask-Dance for OAuth.
New OAuth accounts receive a workspace; admin-created accounts do not receive one
automatically.

## Authentication Methods

### Email/Password

Admins create email/password accounts. Self-registration, email confirmation,
and email password recovery are disabled in `enferno/settings.py`.

- **Argon2** password hashing (configured in settings)
- Email-only login (no usernames)
- Password changes for authenticated users; admin resets through the CLI
- Minimum password length configured as 12 characters

### OAuth (Social Login)

Supported providers:
- **Google** (profile and email scopes)
- **GitHub** (user:email scope)

New OAuth accounts receive a workspace. OAuth never signs in to an account that
already exists under the same email: that user signs in the way they did before,
then connects Google or GitHub under Security settings, where they can also
disconnect it as long as another way to sign in remains. The one exception is a
workspace invite nobody has claimed yet: the invited person claims it by signing in
with a provider that has verified the address. Deactivated accounts cannot sign in
through OAuth.

## Inviting Members

Workspace admins add members by email and never set passwords, because anyone can
become a workspace admin. An address with an account is added to the workspace
directly. A new address gets an unclaimed invite, emailed when `MAIL_SERVER` is set,
and the person joins by signing in with Google or GitHub using that address. Invites
need at least one provider configured. Superadmins can still create users with a
password from the admin panel.

## Terms and Privacy

Set `TERMS_URL` and `PRIVACY_URL` to show a Terms and Privacy notice on the sign-in and
registration pages. The notice stays hidden until both are set.

## OAuth Setup

Each provider's login button appears once both its client ID and secret are set.
Remove them to turn the provider off.

### Google OAuth

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create credentials → OAuth client ID
3. Add authorized redirect URI: `https://yourdomain.com/login/google/authorized`

```bash
# .env
GOOGLE_OAUTH_CLIENT_ID=your_client_id
GOOGLE_OAUTH_CLIENT_SECRET=your_secret
```

### GitHub OAuth

1. Go to [GitHub Developer Settings](https://github.com/settings/developers)
2. New OAuth App
3. Set callback URL: `https://yourdomain.com/login/github/authorized`

```bash
# .env
GITHUB_OAUTH_CLIENT_ID=your_client_id
GITHUB_OAUTH_CLIENT_SECRET=your_secret
```

## Two-Factor Authentication

ReadyKit supports multiple 2FA methods. A user who has enabled one is asked for
it after Google or GitHub sign-in as well as after password sign-in.

### TOTP (Authenticator Apps)

Users can enable TOTP via their security settings. Works with any authenticator app (Google Authenticator, Authy, 1Password, etc.).

### WebAuthn (Passkeys/Security Keys)

Hardware security keys and passkeys are supported via WebAuthn. Users can register multiple devices.

### Recovery Codes

When 2FA is enabled, users receive 3 recovery codes. These can be regenerated if lost.

## Session Management

Local setup stores sessions in the SQLAlchemy database. The full setup uses Redis:

```bash
# .env
REDIS_SESSION=redis://localhost:6379/1
```

Install Redis support with `uv sync --extra dev --extra full`. If both `REDIS_URL`
and `REDIS_SESSION` are set, `REDIS_URL` takes precedence.

Session security features:
- **Strong protection**: IP + user agent validation
- **Cookies**: HttpOnly and SameSite=Lax; Secure is disabled for local HTTP setup
- **Workspace context**: Cleared on login/logout; protected routes recheck membership

## Platform Roles vs Workspace Roles

ReadyKit has two role systems:

### Platform Roles

Platform access uses `User.is_superadmin`, a Boolean field:

| Role | Access |
|------|--------|
| **is_superadmin=True** | Platform administration and user management |
| **admin role record** | Legacy role; assigning it alone does not grant superadmin access |

Workspace routes still require workspace membership and the appropriate role.

Create a superadmin:
```bash
uv run flask install
# or
uv run flask create -e admin@example.com --super-admin  # Prompts for a password
```

### Workspace Roles

Applied to membership within a workspace (see [Teams](/teams)):

| Role | Access |
|------|--------|
| **admin** | Billing, members, settings, all data |
| **member** | Standard workspace access |

## Route Protection

### Require Login

```python
from flask_security import auth_required


@app.route("/account/")
@auth_required()
def account():
    return render_template("account.html")
```

### Require Platform Role

```python
from enferno.services.auth import require_superadmin


@app.route("/admin/")
@require_superadmin()
def admin_panel():
    return render_template("admin/index.html")
```

### Require Workspace Access

```python
from enferno.services.workspace import require_workspace_access


@app.route("/workspace/<int:workspace_id>/data/")
@require_workspace_access("member")  # or "admin"
def workspace_data(workspace_id):
    return render_template("data.html")
```

## Security Configuration

Key settings in `.env`:

```bash
# Auto-generated by setup.sh
SECRET_KEY=your_secure_key
SECURITY_PASSWORD_SALT=your_salt
SECURITY_TOTP_SECRETS=your_totp_secrets

# Session settings
SESSION_COOKIE_SECURE=True  # HTTPS deployments
SESSION_COOKIE_HTTPONLY=True
SESSION_COOKIE_SAMESITE=Lax

# Reverse proxies in front of the app; unset, forwarded addresses are ignored
TRUSTED_PROXIES=1
```

Registration, recovery, password policy, session protection, and the one-hour
session lifetime are configured in `enferno/settings.py`. Setting similarly named
variables in `.env` does not override constants that `Config` does not read.

## Email Configuration

Mail configuration available through `.env`:

```bash
# .env
MAIL_SERVER=your_smtp_host
MAIL_USERNAME=your_email
MAIL_PASSWORD=your_app_password
MAIL_PORT=465
MAIL_USE_SSL=True
MAIL_USE_TLS=False
SECURITY_EMAIL_SENDER=noreply@yourdomain.com
```

The defaults are port 465 with SSL on and TLS off. For a provider that uses STARTTLS,
set `MAIL_PORT=587`, `MAIL_USE_SSL=False` and `MAIL_USE_TLS=True`.

Check your settings by sending a test email:

```bash
uv run flask mail-test --to you@example.com
```

Mail credentials alone do not enable password recovery or confirmation flows.

## User Model

```python
from enferno.user.models import User

# Get user's workspaces
workspaces = user.get_workspaces()

# Get role in specific workspace
role = user.get_workspace_role(workspace_id)

# Check if superadmin
if user.is_superadmin:
    # Platform admin access
    pass
```

## Important Security Notes

::: warning
Email changes are disabled (`SECURITY_EMAIL_CHANGEABLE=False`); email is the login identity.
:::

::: info
Selected workspace context is cleared on login/logout. Workspace routes must still
check membership and scope every data query.
:::

## CLI Commands

```bash
# Create admin user (interactive)
uv run flask install

# Create user with specific options
uv run flask create -e user@example.com
uv run flask create -e admin@example.com --super-admin

# Reset password
uv run flask reset -e user@example.com

# Add platform role
uv run flask add-role -e user@example.com -r admin
```
