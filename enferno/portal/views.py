import smtplib
from datetime import datetime

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_mail import Message
from flask_security import auth_required, current_user
from sqlalchemy.exc import IntegrityError

from enferno.extensions import db, mail
from enferno.services.auth import require_superadmin_api
from enferno.services.billing import HostedBilling
from enferno.services.workspace import WorkspaceService, require_workspace_access
from enferno.user.models import Activity, APIKey, Membership, OAuth, User, Workspace

portal = Blueprint("portal", __name__, static_folder="../static")

OAUTH_PROVIDERS = {"google": "Google", "github": "GitHub"}


@portal.before_request
@auth_required("session")
def before_request():
    """Ensure all portal routes require authentication"""
    pass


@portal.get("/dashboard/")
def dashboard():
    """Show workspace selection for user (or auto-redirect if only one)"""
    workspaces = current_user.get_workspaces()

    # Auto-redirect solo users to their workspace (make workspaces invisible)
    if len(workspaces) == 1 and not current_user.is_superadmin:
        return redirect(
            url_for("portal.switch_workspace", workspace_id=workspaces[0].id)
        )

    # Add user role to each workspace dict
    workspace_data = [
        {**ws.to_dict(), "user_role": current_user.get_workspace_role(ws.id)}
        for ws in workspaces
    ]

    return render_template("dashboard.html", workspaces=workspace_data)


# Page Routes (use session for workspace context)


@portal.get("/workspace/")
@require_workspace_access("member")
def workspace_view():
    """Main workspace interface"""
    return render_template(
        "workspace.html",
        workspace=g.current_workspace,
        user_role=g.user_workspace_role,
    )


@portal.get("/workspace/team/")
@require_workspace_access("admin")
def workspace_team():
    """Team management (admin only)"""
    return render_template(
        "workspace_team.html",
        workspace=g.current_workspace,
        user_role=g.user_workspace_role,
    )


@portal.get("/workspace/settings/")
@require_workspace_access("member")
def workspace_settings():
    """Workspace settings"""
    return render_template(
        "workspace_settings.html",
        workspace=g.current_workspace,
        user_role=g.user_workspace_role,
        pro_price=current_app.config.get("PRO_PRICE_DISPLAY", "$29"),
        pro_interval=current_app.config.get("PRO_PRICE_INTERVAL", "month"),
        payment_issue=_payment_issue(g.current_workspace, g.user_workspace_role),
    )


def _payment_issue(workspace, role):
    if role != "admin" or workspace.is_pro or not workspace.billing_customer_id:
        return False
    try:
        return HostedBilling.has_payment_issue(workspace.billing_customer_id)
    except Exception:
        # Settings must render when the provider is unreachable.
        current_app.logger.exception("Could not check billing status")
        return False


@portal.get("/settings/profile")
def profile():
    """User profile settings"""
    return render_template("profile.html")


@portal.get("/settings/security")
def security_settings():
    """Combined security settings: password + 2FA"""
    from flask_wtf.csrf import generate_csrf

    connected = {oauth.provider for oauth in current_user.oauth_accounts}
    providers = [
        {"name": name, "title": title, "connected": name in connected}
        for name, title in OAUTH_PROVIDERS.items()
        if name in current_app.blueprints
    ]
    return render_template(
        "security_settings.html", csrf_token=generate_csrf(), providers=providers
    )


@portal.post("/settings/connect/<provider>")
def connect_oauth(provider):
    """Start the provider's OAuth flow to link it to the signed-in user."""
    if provider not in OAUTH_PROVIDERS or provider not in current_app.blueprints:
        abort(404)
    session["oauth_connect"] = provider
    return redirect(url_for(f"{provider}.login"))


@portal.post("/settings/disconnect/<provider>")
def disconnect_oauth(provider):
    """Unlink a provider, unless it is the user's only way to sign in."""
    if provider not in OAUTH_PROVIDERS:
        abort(404)
    accounts = current_user.oauth_accounts
    others = accounts.filter(OAuth.provider != provider).count()
    if not current_user.password_set and not others:
        flash(
            f"Set a password or connect another provider before disconnecting "
            f"{OAUTH_PROVIDERS[provider]}.",
            "error",
        )
    elif accounts.filter_by(provider=provider).delete():
        # Activity.register commits the unlink and its audit entry together
        Activity.register(current_user.id, "OAuth Disconnected", {"provider": provider})
        flash(f"{OAUTH_PROVIDERS[provider]} disconnected.", "success")
    return redirect(url_for("portal.security_settings"))


@portal.get("/workspace/keys/")
@require_workspace_access("member")
def workspace_api_keys():
    """API key management page"""
    return render_template(
        "workspace_keys.html",
        workspace=g.current_workspace,
        user_role=g.user_workspace_role,
    )


@portal.get("/api/workspace/<int:workspace_id>/keys")
@require_workspace_access("member")
def list_api_keys(workspace_id):
    """List API keys for workspace"""
    keys = (
        db.session.execute(
            db.select(APIKey)
            .where(APIKey.workspace_id == workspace_id, APIKey.is_active.is_(True))
            .order_by(APIKey.created_at.desc())
        )
        .scalars()
        .all()
    )
    return jsonify({"keys": [k.to_dict() for k in keys]})


@portal.post("/api/workspace/<int:workspace_id>/keys")
@require_workspace_access("admin")
def create_api_key(workspace_id):
    """Create a new API key"""
    data = request.get_json() or {}
    name = data.get("name", "").strip()
    if not name:
        return jsonify({"error": "Key name is required"}), 400

    full_key, prefix, key_hash = APIKey.generate_key()
    api_key = APIKey(
        workspace_id=workspace_id,
        user_id=current_user.id,
        name=name,
        prefix=prefix,
        key_hash=key_hash,
    )
    db.session.add(api_key)
    db.session.commit()

    return jsonify({"key": full_key, "id": api_key.id, "name": name, "prefix": prefix})


@portal.delete("/api/workspace/<int:workspace_id>/keys/<int:key_id>")
@require_workspace_access("admin")
def revoke_api_key(workspace_id, key_id):
    """Revoke an API key"""
    api_key = db.session.execute(
        db.select(APIKey).where(
            APIKey.id == key_id, APIKey.workspace_id == workspace_id
        )
    ).scalar_one_or_none()

    if not api_key:
        return jsonify({"error": "Key not found"}), 404

    api_key.is_active = False
    db.session.commit()
    return jsonify({"message": "Key revoked"})


@portal.get("/workspace/<int:workspace_id>/switch/")
@auth_required("session")
def switch_workspace(workspace_id):
    """Switch to a workspace"""
    if current_user.get_workspace_role(workspace_id):
        session["current_workspace_id"] = workspace_id
        return redirect(url_for("portal.workspace_view"))
    else:
        return redirect(url_for("portal.dashboard"))


# API Endpoints (keep workspace_id in URL for REST correctness)
@portal.post("/api/workspaces")
@require_superadmin_api()
def create_workspace():
    """Create new workspace - super admin only"""

    data = request.get_json()
    name = data.get("name", "").strip()

    if not name:
        return jsonify({"error": "Workspace name is required"}), 400

    try:
        workspace = WorkspaceService.create_workspace(name, current_user)
        return jsonify(
            {
                "message": "Workspace created successfully",
                "workspace": workspace.to_dict(),
            }
        )
    except Exception:
        return jsonify({"error": "Failed to create workspace"}), 500


@portal.get("/api/workspace/<int:workspace_id>/stats")
@require_workspace_access("member")
def workspace_stats(workspace_id):
    """Get workspace statistics"""
    member_count = db.session.execute(
        db.select(db.func.count(Membership.user_id)).where(
            Membership.workspace_id == workspace_id
        )
    ).scalar()

    return jsonify({"member_count": member_count or 0})


@portal.put("/api/workspace/<int:workspace_id>")
@require_workspace_access("admin")
def workspace_update(workspace_id):
    """Update workspace details"""
    data = request.get_json(silent=True) or {}

    if "name" in data:
        g.current_workspace.name = data["name"]

    try:
        db.session.commit()
        return jsonify({"message": "Workspace updated successfully"})
    except Exception:
        db.session.rollback()
        return jsonify({"error": "Failed to update workspace"}), 400


@portal.put("/api/profile")
@auth_required("session")
def profile_update():
    """Update user profile"""
    data = request.get_json(silent=True) or {}

    # Email changes not allowed - critical for multi-tenant security
    if "email" in data:
        return jsonify({"error": "Email cannot be changed"}), 400

    if "name" in data:
        current_user.name = data["name"]

    try:
        db.session.commit()
        return jsonify({"message": "Profile updated successfully"})
    except Exception:
        db.session.rollback()
        return jsonify({"error": "Failed to update profile"}), 400


@portal.post("/api/workspace/<int:workspace_id>/members")
@require_workspace_access("member")
def workspace_members(workspace_id):
    """List workspace members with pagination"""
    data = request.get_json() or {}
    options = data.get("options", {})
    page = options.get("page", 1)
    per_page = options.get("itemsPerPage", 25)

    # Get members with user info
    query = (
        db.select(Membership, User)
        .join(User)
        .where(Membership.workspace_id == workspace_id)
    )

    # Get total count
    total_count = db.session.scalar(
        db.select(db.func.count())
        .select_from(Membership)
        .where(Membership.workspace_id == workspace_id)
    )

    # Get paginated results
    memberships = db.session.execute(
        query.offset((page - 1) * per_page).limit(per_page)
    ).all()

    items = []
    for membership, user in memberships:
        items.append(
            {
                "user_id": user.id,
                "name": user.name,
                "email": user.email,
                "role": membership.role,
                "created_at": membership.created_at.isoformat()
                if membership.created_at
                else None,
            }
        )

    return jsonify({"items": items, "total": total_count, "perPage": per_page})


@portal.post("/api/workspace/<int:workspace_id>/members/add")
@require_workspace_access("admin")
def add_workspace_member(workspace_id):
    """Add a member by email, inviting them if they have no account yet.

    Workspace admins never set passwords: anyone can become one, so a password
    they chose would let them sign in as whoever owns the address. A new member
    claims the invite by signing in with Google or GitHub under that email.
    """
    data = request.get_json() or {}
    email = (data.get("email") or "").strip()
    role = data.get("role", "member")
    if not email:
        return jsonify({"error": "Email is required"}), 400

    config = current_app.config
    user = db.session.execute(
        db.select(User).where(db.func.lower(User.email) == email.lower())
    ).scalar_one_or_none()
    invite = user is None
    if invite:
        if not (config["GOOGLE_AUTH_ENABLED"] or config["GITHUB_AUTH_ENABLED"]):
            return jsonify(
                {"error": "Invites need Google or GitHub sign-in to be configured"}
            ), 400
        user = User(
            email=email,
            username=email,
            name=(data.get("name") or "").strip(),
            password=User.random_password(),
            password_set=False,
            active=True,
        )
        db.session.add(user)

    try:
        db.session.flush()
        WorkspaceService.add_member(workspace_id, user, role)
        db.session.commit()
    except (IntegrityError, ValueError) as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 400

    if not invite:
        return jsonify({"message": f"{user.email} added to workspace"})
    if not config.get("MAIL_SERVER"):
        return jsonify(
            {
                "message": f"Invited {email}. Ask them to sign in with Google or "
                "GitHub using this email."
            }
        )
    try:
        mail.send(
            Message(
                subject=f"You're invited to {g.current_workspace.name}",
                recipients=[email],
                sender=config["SECURITY_EMAIL_SENDER"],
                body=(
                    f"{current_user.name or current_user.email} added you to "
                    f"{g.current_workspace.name}. Sign in with Google or GitHub "
                    f"using {email} to join: {url_for('security.login', _external=True)}"
                ),
            )
        )
    except (smtplib.SMTPException, OSError):
        current_app.logger.exception("Invite email to %s failed", email)
        return jsonify(
            {"message": f"Invited {email}, but the email failed. Check mail settings."}
        )
    return jsonify({"message": f"Invite sent to {email}"})


@portal.put("/api/workspace/<int:workspace_id>/members/<int:user_id>")
@require_workspace_access("admin")
def update_workspace_member(workspace_id, user_id):
    """Update member role"""
    data = request.get_json()
    new_role = data.get("role")

    if new_role not in ["admin", "member"]:
        return jsonify({"error": "Invalid role"}), 400

    try:
        success = WorkspaceService.update_member_role(workspace_id, user_id, new_role)
        if success:
            return jsonify({"message": "Role updated successfully"})
        else:
            return jsonify({"error": "Failed to update role"}), 400
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


@portal.delete("/api/workspace/<int:workspace_id>/members/<int:user_id>")
@require_workspace_access("admin")
def remove_workspace_member(workspace_id, user_id):
    """Remove member from workspace"""
    if user_id == current_user.id:
        return jsonify({"error": "Cannot remove yourself from workspace"}), 400

    try:
        success = WorkspaceService.remove_member(workspace_id, user_id)
        if success:
            return jsonify({"message": "Member removed from workspace"})
        else:
            return jsonify({"error": "Failed to remove member"}), 400
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


# Super Admin API Endpoints
@portal.get("/api/admin/stats")
@require_superadmin_api()
def admin_stats():
    """Get platform statistics - super admin only"""
    today = datetime.now().date()

    # Total counts
    total_workspaces = (
        db.session.execute(db.select(db.func.count(Workspace.id))).scalar() or 0
    )

    total_users = db.session.execute(db.select(db.func.count(User.id))).scalar() or 0

    # New users today
    new_users_today = (
        db.session.execute(
            db.select(db.func.count(User.id)).where(
                db.func.date(User.created_at) == today
            )
        ).scalar()
        or 0
    )

    # Active workspaces (have members)
    active_workspaces = (
        db.session.execute(
            db.select(db.func.count(db.func.distinct(Membership.workspace_id)))
        ).scalar()
        or 0
    )

    return jsonify(
        {
            "total_workspaces": total_workspaces,
            "total_users": total_users,
            "new_users_today": new_users_today,
            "active_workspaces": active_workspaces,
        }
    )


@portal.get("/api/admin/workspaces")
@require_superadmin_api()
def admin_workspaces():
    """Get all workspaces - super admin only"""

    # Get all workspaces with owner and member count
    workspaces_query = (
        db.select(
            Workspace, User, db.func.count(Membership.user_id).label("member_count")
        )
        .join(User, Workspace.owner_id == User.id)
        .outerjoin(Membership, Workspace.id == Membership.workspace_id)
        .group_by(Workspace.id, User.id)
    )

    results = db.session.execute(workspaces_query).all()

    workspaces = []
    for workspace, owner, member_count in results:
        workspaces.append(
            {
                "id": workspace.id,
                "name": workspace.name,
                "slug": workspace.slug,
                "owner_name": owner.name,
                "owner_email": owner.email,
                "member_count": member_count or 0,
                "created_at": workspace.created_at.isoformat()
                if workspace.created_at
                else None,
            }
        )

    return jsonify({"workspaces": workspaces})


@portal.get("/api/admin/users")
@require_superadmin_api()
def admin_users():
    """Get all users with workspace counts - super admin only"""

    # Get users with workspace counts
    users_query = (
        db.select(User, db.func.count(Membership.workspace_id).label("workspace_count"))
        .outerjoin(Membership, User.id == Membership.user_id)
        .group_by(User.id)
        .order_by(User.created_at.desc())
    )

    results = db.session.execute(users_query).all()

    user_data = []
    for user, workspace_count in results:
        user_data.append(
            {
                "id": user.id,
                "name": user.name,
                "email": user.email,
                "workspace_count": workspace_count or 0,
                "active": user.active,
                "is_superadmin": user.is_superadmin,
                "role_display": "Super Admin" if user.is_superadmin else "User",
                "created_at": user.created_at.isoformat() if user.created_at else None,
                "last_login_at": user.last_login_at.isoformat()
                if user.last_login_at
                else None,
            }
        )

    return jsonify({"users": user_data})


# Billing Routes (use session for workspace context)
@portal.get("/workspace/upgrade")
@require_workspace_access("admin")
def upgrade_workspace():
    """Redirect to hosted checkout for workspace upgrade"""
    workspace = g.current_workspace

    # Prevent duplicate subscriptions - redirect to billing portal if already Pro
    if workspace.is_pro:
        if workspace.billing_customer_id:
            return redirect(url_for("portal.billing_portal"))
        else:
            return redirect(url_for("portal.workspace_settings"))

    # A new checkout would start a second subscription beside the unpaid one.
    if workspace.billing_customer_id and HostedBilling.has_payment_issue(
        workspace.billing_customer_id
    ):
        return redirect(url_for("portal.billing_portal"))

    try:
        checkout_session = HostedBilling.create_upgrade_session(
            workspace.id, current_user.email, request.url_root
        )
        return redirect(checkout_session.url)
    except Exception as e:
        current_app.logger.error(f"Checkout session error: {e}")
        return jsonify(
            {"error": "Failed to create checkout session", "details": str(e)}
        ), 500


@portal.get("/workspace/billing")
@require_workspace_access("admin")
def billing_portal():
    """Redirect to billing provider's customer portal"""
    workspace = g.current_workspace
    if workspace.billing_customer_id:
        try:
            portal_session = HostedBilling.create_portal_session(
                workspace.billing_customer_id, workspace.id, request.url_root
            )
            return redirect(portal_session.url)
        except Exception as e:
            error_msg = str(e)
            current_app.logger.error(f"Billing portal error: {error_msg}")
            return render_template(
                "billing_error.html",
                error_type="portal_error",
                title="Billing Portal Error",
                message="Unable to access billing portal at this time.",
                action_text="Try Again Later",
                action_url="/workspace/settings/",
                details=error_msg,
            )
    else:
        return redirect(url_for("portal.upgrade_workspace"))


@portal.get("/billing/success")
@auth_required("session")
def billing_success():
    """Handle successful checkout - validate and upgrade workspace"""
    # Stripe uses ?session_id=, Chargebee uses ?id=
    session_id = request.args.get("session_id") or request.args.get("id")

    if not session_id:
        return redirect("/dashboard")

    try:
        workspace_id = HostedBilling.handle_successful_payment(session_id)
        if workspace_id:
            return render_template("billing_success.html", success=True)
    except Exception as e:
        current_app.logger.error(f"Payment processing error: {str(e)}")

    return render_template(
        "billing_error.html",
        error_type="payment_failed",
        title="Payment not confirmed",
        message="We could not confirm this checkout. If you were charged, your plan "
        "updates as soon as the payment provider confirms it.",
        action_text="Back to workspace settings",
        action_url="/workspace/settings/",
    )
