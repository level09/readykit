import datetime

from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    request,
    send_from_directory,
    session,
    url_for,
)
from flask.templating import render_template
from flask_dance.consumer import oauth_authorized, oauth_error
from flask_security import current_user, login_user, logout_user
from oauthlib.oauth2.rfc6749.errors import OAuth2Error
from sqlalchemy.orm.exc import NoResultFound

from enferno.extensions import db
from enferno.portal.views import OAUTH_PROVIDERS
from enferno.services.workspace import WorkspaceService
from enferno.user.models import Activity, OAuth, User

public = Blueprint("public", __name__, static_folder="../static")


def create_oauth_user(provider_data):
    """Create a new user from OAuth data."""
    now = datetime.datetime.now()
    user = User(
        email=provider_data.get("email"),
        username=provider_data.get("email"),
        name=provider_data.get("name", ""),
        password=User.random_password(),
        password_set=False,  # OAuth users don't know their random password
        active=True,
        confirmed_at=now,
    )
    return user


def get_oauth_user_data(blueprint):
    """Return the provider's user data; email is None unless the provider verified it.

    New accounts and claimed invites are keyed by email, so an unverified address
    would let anyone who registers it at the provider take that email.
    """
    if not blueprint:
        return None

    if blueprint.name == "google":
        resp = blueprint.session.get("/oauth2/v2/userinfo")
        if not resp.ok:
            current_app.logger.error(f"Failed to fetch user info: {resp.text}")
            return None
        data = resp.json()
        if not data.get("verified_email"):
            data["email"] = None
        return data
    elif blueprint.name == "github":
        resp = blueprint.session.get("/user")
        if not resp.ok:
            current_app.logger.error(f"Failed to fetch GitHub user info: {resp.text}")
            return None
        data = resp.json()
        # Linked users sign in by provider ID, so a failed email lookup only blocks linking.
        email = None
        email_resp = blueprint.session.get("/user/emails")
        if email_resp.ok:
            email = next(
                (
                    e["email"]
                    for e in email_resp.json()
                    if e["primary"] and e["verified"]
                ),
                None,
            )
        else:
            current_app.logger.warning(
                f"Failed to fetch GitHub emails ({email_resp.status_code}): {email_resp.text}"
            )
        return {
            "id": str(data["id"]),  # Convert to string to match Google's ID format
            "email": email,
            "name": data.get("name") or data.get("login"),
        }
    return None


@public.get("/")
def index():
    return render_template("index.html")


@public.get("/robots.txt")
def static_from_root():
    return send_from_directory(public.static_folder, request.path[1:])


# Handle pre-OAuth login check
def before_oauth_login():
    if (
        request.endpoint in ["google.login", "github.login"]
        and current_user.is_authenticated
        and session.get("oauth_connect") != request.blueprint
    ):
        flash("Please sign out before proceeding.", category="warning")
        return redirect(url_for("portal.dashboard"))


# Register the check for all OAuth routes
public.before_app_request(before_oauth_login)


def connect_provider(provider, provider_user_id, token):
    """Link a provider account to the signed-in user, who just proved both."""
    oauth = OAuth.query.filter_by(
        provider=provider, provider_user_id=provider_user_id
    ).one_or_none()
    title = OAUTH_PROVIDERS[provider]
    if oauth and oauth.user_id != current_user.id:
        flash(f"This {title} account is connected to another user.", "error")
    elif oauth:
        flash(f"{title} is already connected.", "info")
    else:
        db.session.add(
            OAuth(
                provider=provider,
                provider_user_id=provider_user_id,
                token=token,
                user_id=current_user.id,
            )
        )
        # Activity.register commits the link and its audit entry together
        Activity.register(current_user.id, "OAuth Connected", {"provider": provider})
        flash(f"{title} connected.", "success")
    return redirect(url_for("portal.security_settings"))


@oauth_authorized.connect
def oauth_logged_in(blueprint, token):
    if not token:
        current_app.logger.error(
            f"OAuth login failed: No token received for {blueprint.name}"
        )
        flash("Authentication failed.", category="error")
        return False

    try:
        # Get user info from provider
        provider_data = get_oauth_user_data(blueprint)
        if not provider_data:
            flash("Authentication failed.", category="error")
            return False

        user_id = provider_data["id"]

        # Started from the security settings by a signed-in user.
        if (
            session.pop("oauth_connect", None) == blueprint.name
            and current_user.is_authenticated
        ):
            return connect_provider(blueprint.name, user_id, token)

        # First check if we already have OAuth entry
        query = OAuth.query.filter_by(provider=blueprint.name, provider_user_id=user_id)
        try:
            oauth = query.one()
        except NoResultFound:
            oauth = OAuth(
                provider=blueprint.name, provider_user_id=user_id, token=token
            )

        if not oauth.user and not provider_data.get("email"):
            flash(
                f"Could not confirm a verified {blueprint.name.title()} email.",
                category="error",
            )
            return False

        if oauth.user:
            user = oauth.user
            if not user.active:
                flash("Your account has been deactivated.", category="error")
                return redirect(url_for("security.login"))
        # Password login matches emails case-insensitively; this lookup must agree.
        elif user := User.query.filter(
            db.func.lower(User.email) == provider_data["email"].lower()
        ).first():
            # Email ownership at an IdP does not prove ownership of an account
            # someone else may have created with that address. The one exception
            # is an unclaimed invite: no one knows its random password.
            if user.password_set or user.login_count or not user.active:
                flash(
                    "An account with this email already exists. "
                    "Sign in the way you did before, then connect "
                    f"{OAUTH_PROVIDERS[blueprint.name]} in your security settings.",
                    category="error",
                )
                return redirect(url_for("security.login"))
            oauth.user = user
            db.session.add(oauth)
        else:
            # Create new user with workspace
            user = create_oauth_user(provider_data)
            oauth.user = user
            db.session.add_all([user, oauth])
            db.session.flush()  # Get user ID before creating workspace

            # Only create workspace if user doesn't already have one
            # (handles edge case of orphaned data from deleted users)
            if not user.get_workspaces():
                WorkspaceService.create_workspace(
                    name="", owner_user=user, auto_name=True
                )
            flash("Welcome! Your workspace has been created.")

        if current_user.is_authenticated and current_user.id != user.id:
            logout_user()

        # The provider login is a first factor only; enrolled local 2FA still applies.
        response = current_app.extensions["security"].two_factor_plugins.tf_enter(
            user, False, "oauth", next_loc=None
        )
        if response:
            return response

        # login_user records the login time, address and count (SECURITY_TRACKABLE).
        login_user(user, authn_via=["oauth"])
        # Flask-Security's own views commit after login; this one must do it itself.
        db.session.commit()
        return redirect(url_for("portal.dashboard"))

    except OAuth2Error as e:
        current_app.logger.error(f"OAuth2Error during {blueprint.name} login: {str(e)}")
        flash("Authentication failed.", category="error")
        return False


@oauth_error.connect
def oauth_error(blueprint, message, response):
    current_app.logger.error(
        f"OAuth error from {blueprint.name}: {message}, Response: {response}"
    )
    flash("Authentication failed.", category="error")
