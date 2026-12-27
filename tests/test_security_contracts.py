import pytest
from flask import g, session
from flask_login import login_user
from flask_security.utils import hash_password, verify_password
from werkzeug.exceptions import Forbidden

from enferno.extensions import db
from enferno.services.billing import PROVIDER
from enferno.services.workspace import require_workspace_access
from enferno.user.models import Membership, User, Workspace


def _create_user(email):
    user = User(
        email=email,
        password=hash_password("correct horse battery staple"),
        active=True,
    )
    db.session.add(user)
    db.session.flush()
    return user


def _create_workspace(name, owner):
    workspace = Workspace(name=name, slug=name.lower(), owner_id=owner.id)
    db.session.add(workspace)
    db.session.flush()
    db.session.add(
        Membership(workspace_id=workspace.id, user_id=owner.id, role="admin")
    )
    db.session.commit()
    return workspace


def test_password_hash_round_trip_uses_supported_backend(app):
    with app.app_context():
        password_hash = hash_password("correct horse battery staple")

        assert verify_password("correct horse battery staple", password_hash)
        assert not verify_password("wrong password", password_hash)


def test_member_cannot_access_another_workspace(app):
    with app.app_context():
        member = _create_user("member@example.com")
        member_workspace = _create_workspace("Member", member)
        other_owner = _create_user("other@example.com")
        other_workspace = _create_workspace("Other", other_owner)

        @require_workspace_access("member")
        def endpoint(workspace_id):
            return g.current_workspace.id

        with app.test_request_context(
            f"/api/workspace/{other_workspace.id}",
            method="GET",
        ):
            login_user(member)
            session["current_workspace_id"] = member_workspace.id

            with pytest.raises(Forbidden):
                endpoint(workspace_id=other_workspace.id)


def test_member_cannot_use_admin_route(app):
    with app.app_context():
        owner = _create_user("owner@example.com")
        workspace = _create_workspace("Team", owner)
        member = _create_user("member@example.com")
        db.session.add(
            Membership(
                workspace_id=workspace.id,
                user_id=member.id,
                role="member",
            )
        )
        db.session.commit()

        @require_workspace_access("admin")
        def endpoint(workspace_id):
            return g.current_workspace.id

        with app.test_request_context(
            f"/api/workspace/{workspace.id}",
            method="POST",
        ):
            login_user(member)

            with pytest.raises(Forbidden):
                endpoint(workspace_id=workspace.id)


@pytest.mark.skipif(PROVIDER != "stripe", reason="Stripe provider only")
def test_stripe_webhook_rejects_invalid_signature(app):
    response = app.test_client().post(
        "/stripe/webhook",
        data=b"{}",
        headers={"Stripe-Signature": "invalid"},
    )

    assert response.status_code == 400


@pytest.mark.parametrize(
    "email,accepted",
    [
        ("owner@example.com", True),
        ("Owner@Example.COM", True),
        ("<b>owner@example.com", False),
        ("not-an-email", False),
    ],
)
def test_password_login_normalizes_email(app, email, accepted):
    from flask_security.utils import hash_password

    from enferno.extensions import db
    from enferno.user.models import User

    db.session.add(
        User(
            email="owner@example.com",
            password=hash_password("Correct-Horse-9"),
            active=True,
        )
    )
    db.session.commit()
    client = app.test_client()

    client.post("/login", data={"email": email, "password": "Correct-Horse-9"})

    with client.session_transaction() as session:
        assert bool(session.get("_user_id")) is accepted


@pytest.mark.parametrize("submitted", [{}, {"password": ""}, {"password": None}])
def test_user_update_without_password_keeps_current_password(app, submitted):
    user = User(email="keep@example.com", password=hash_password("Original-Pass-1"))
    db.session.add(user)
    db.session.commit()

    user.from_dict({"name": "Renamed", **submitted})

    assert verify_password("Original-Pass-1", user.password)


def test_user_update_with_password_sets_it(app):
    user = User(email="change@example.com", password=hash_password("Original-Pass-1"))
    db.session.add(user)
    db.session.commit()

    user.from_dict({"password": "Replacement-Pass-2"})

    assert verify_password("Replacement-Pass-2", user.password)


@pytest.mark.parametrize("configured", [False, True])
def test_sign_in_shows_legal_notice_only_when_configured(app, monkeypatch, configured):
    urls = ("https://example.com/terms", "https://example.com/privacy")
    monkeypatch.setitem(app.config, "TERMS_URL", urls[0] if configured else None)
    monkeypatch.setitem(app.config, "PRIVACY_URL", urls[1] if configured else None)

    page = app.test_client().get("/login").get_data(as_text=True)

    assert ("Privacy Policy" in page) is configured
    assert 'href="#"' not in page


def _superadmin_client(app):
    admin = _create_user("root@example.com")
    admin.is_superadmin = True
    db.session.commit()
    client = app.test_client()
    client.post(
        "/login",
        data={"email": admin.email, "password": "correct horse battery staple"},
    )
    # The fixture's app context outlives the request and keeps its cached user.
    g.pop("_login_user", None)
    return client, admin.id


def test_superadmin_cannot_delete_own_account(app):
    client, admin_id = _superadmin_client(app)

    response = client.delete(f"/api/user/{admin_id}")

    assert response.status_code == 400
    assert db.session.get(User, admin_id)


def test_superadmin_cannot_deactivate_own_account(app):
    client, admin_id = _superadmin_client(app)

    response = client.post(f"/api/user/{admin_id}", json={"item": {"active": False}})

    assert response.status_code == 400
    db.session.expire_all()
    assert db.session.get(User, admin_id).active


def test_login_replaces_the_session_id(app):
    _create_user("fixation@example.com")
    db.session.commit()
    client = app.test_client()
    with client.session_transaction() as planted:
        planted["marker"] = 1
    before = client.get_cookie("session").value

    client.post(
        "/login",
        data={
            "email": "fixation@example.com",
            "password": "correct horse battery staple",
        },
    )

    assert client.get_cookie("session").value != before


def test_two_factor_setup_renders_a_qr_code(app):
    totp = app.extensions["security"].totp_factory

    details = totp.fetch_setup_values(totp.generate_totp_secret(), User(email="a@b.co"))

    assert details["image"].startswith("data:image/svg+xml;base64,")
