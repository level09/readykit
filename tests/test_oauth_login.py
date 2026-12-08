import json
from urllib.parse import parse_qs, urlsplit

import pytest
import requests
from flask import g
from flask_security.utils import hash_password

from enferno.extensions import db
from enferno.user.models import OAuth, User


@pytest.fixture
def provider(app, monkeypatch):
    """Answer the provider's token and profile endpoints without network access."""
    routes = {
        "/o/oauth2/token": {"access_token": "t", "token_type": "Bearer"},
        "/login/oauth/access_token": {"access_token": "t", "token_type": "bearer"},
        "/oauth2/v2/userinfo": {"id": "g1", "email": "owner@example.com"},
        "/user": {"id": 7, "login": "owner"},
        "/user/emails": [],
    }

    def send(adapter, request, **kwargs):
        body = routes[urlsplit(request.url).path]
        response = requests.Response()
        response.status_code = 500 if body is None else 200
        response.headers["Content-Type"] = "application/json"
        response._content = json.dumps(body).encode()
        response.url = request.url
        response.request = request
        return response

    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", send)
    db.session.add(User(email="owner@example.com", password="unused", active=True))
    db.session.commit()
    return routes


HTTPS = "https://localhost"


def sign_in(app, name, client=None, headers=None):
    client = client or app.test_client()
    # OAuth 2 requires HTTPS; testing over it avoids depending on OAUTHLIB_INSECURE_TRANSPORT.
    start = client.get(f"/login/{name}", base_url=HTTPS)
    state = parse_qs(urlsplit(start.location).query)["state"][0]
    client.get(
        f"/login/{name}/authorized?code=c&state={state}",
        base_url=HTTPS,
        headers=headers,
    )
    with client.session_transaction(base_url=HTTPS) as session:
        return session.get("_user_id")


def owner_id():
    return str(db.session.scalar(db.select(User.fs_uniquifier)))


@pytest.mark.parametrize("verified", [False, True])
def test_google_never_links_an_existing_email(app, provider, verified):
    provider["/oauth2/v2/userinfo"]["verified_email"] = verified

    assert sign_in(app, "google") is None
    assert db.session.scalar(db.select(db.func.count()).select_from(OAuth)) == 0


@pytest.mark.parametrize("verified", [False, True])
def test_github_never_links_an_existing_email(app, provider, verified):
    provider["/user/emails"] = [
        {"email": "owner@example.com", "primary": True, "verified": verified}
    ]

    assert sign_in(app, "github") is None
    assert db.session.scalar(db.select(db.func.count()).select_from(OAuth)) == 0


def link(name, provider_user_id):
    owner = db.session.scalar(db.select(User))
    db.session.add(
        OAuth(
            provider=name,
            provider_user_id=provider_user_id,
            token={"access_token": "old"},
            user=owner,
        )
    )
    db.session.commit()


@pytest.mark.parametrize("linked", [False, True])
def test_github_email_lookup_failure_only_blocks_linking(app, provider, linked):
    provider["/user/emails"] = None  # GitHub answers 500
    if linked:
        link("github", "7")

    signed_in = sign_in(app, "github")

    assert (signed_in == owner_id()) is linked
    assert db.session.scalar(db.select(db.func.count()).select_from(User)) == 1


def test_existing_email_is_matched_case_insensitively(app, provider):
    provider["/oauth2/v2/userinfo"].update(
        email="Owner@Example.COM", verified_email=True
    )

    assert sign_in(app, "google") is None
    assert db.session.scalar(db.select(db.func.count()).select_from(User)) == 1


def test_oauth_refuses_a_deactivated_account(app, provider):
    link("google", "g1")
    db.session.scalar(db.select(User)).active = False
    db.session.commit()

    assert sign_in(app, "google") is None
    assert db.session.scalar(db.select(User.login_count)) is None


@pytest.mark.parametrize("name,provider_user_id", [("google", "g1"), ("github", "7")])
def test_linked_account_signs_in_without_a_verified_email(
    app, provider, name, provider_user_id
):
    link(name, provider_user_id)

    assert sign_in(app, name) == owner_id()


def test_oauth_sign_in_requires_the_enrolled_second_factor(app, provider):
    link("google", "g1")
    totp = app.extensions["security"]._totp_factory
    owner = db.session.scalar(db.select(User))
    owner.tf_primary_method = "authenticator"
    owner.tf_totp_secret = totp.generate_totp_secret()
    db.session.commit()
    client = app.test_client()

    assert sign_in(app, "google", client) is None

    code = totp.generate_totp_password(owner.tf_totp_secret)
    client.post("/tf-validate", data={"code": code}, base_url=HTTPS)
    with client.session_transaction(base_url=HTTPS) as session:
        assert session.get("_user_id") == owner_id()


@pytest.mark.parametrize("header", ["CF-Connecting-IP", "X-Forwarded-For", "X-Real-IP"])
def test_oauth_sign_in_ignores_client_supplied_addresses(app, provider, header):
    link("google", "g1")

    sign_in(app, "google", headers={header: "203.0.113.9"})

    owner = db.session.scalar(db.select(User))
    assert "203.0.113.9" not in (owner.current_login_ip, owner.last_login_ip)


@pytest.mark.parametrize("linked", [False, True])
def test_oauth_sign_in_is_counted_once(app, provider, linked):
    if linked:
        link("google", "g1")
    else:
        provider["/oauth2/v2/userinfo"].update(
            email="new@example.com", verified_email=True
        )

    sign_in(app, "google")

    user = db.session.scalar(db.select(User).order_by(User.id.desc()))
    assert (user.login_count, user.current_login_ip) == (1, "127.0.0.1")


def test_unclaimed_invite_is_claimed_by_a_verified_provider_email(app, provider):
    owner = db.session.scalar(db.select(User))
    owner.password_set = False
    db.session.commit()
    provider["/oauth2/v2/userinfo"]["verified_email"] = True

    assert sign_in(app, "google") == owner_id()
    assert db.session.scalar(db.select(OAuth.user_id)) == owner.id


def signed_in_client(app):
    owner = db.session.scalar(db.select(User))
    owner.password = hash_password("correct horse battery staple")
    db.session.commit()
    client = app.test_client()
    response = client.post(
        "/login",
        data={"email": owner.email, "password": "correct horse battery staple"},
        base_url=HTTPS,
    )
    assert response.location == "/dashboard", response.text[:3000]
    g.pop("_login_user", None)
    return client


def connect(client, name):
    response = client.post(f"/settings/connect/{name}", base_url=HTTPS)
    assert response.location == f"/login/{name}"


def test_connect_links_the_provider_to_the_signed_in_user(app, provider):
    provider["/oauth2/v2/userinfo"].update(email="other@example.com")
    client = signed_in_client(app)

    connect(client, "google")
    assert sign_in(app, "google", client) == owner_id()

    oauth = db.session.scalar(db.select(OAuth))
    assert (oauth.provider, oauth.provider_user_id) == ("google", "g1")
    assert oauth.user.email == "owner@example.com"


def test_connect_refuses_a_provider_account_linked_to_someone_else(app, provider):
    other = User(email="other@example.com", password="unused", active=True)
    db.session.add(
        OAuth(provider="google", provider_user_id="g1", token={}, user=other)
    )
    db.session.commit()
    client = signed_in_client(app)

    connect(client, "google")
    sign_in(app, "google", client)

    assert db.session.scalar(db.select(OAuth.user_id)) == other.id


def test_signed_in_user_cannot_start_oauth_without_connect(app, provider):
    client = signed_in_client(app)

    response = client.get("/login/google", base_url=HTTPS)

    assert response.location == "/dashboard/"


@pytest.mark.parametrize("password_set", [False, True])
def test_disconnect_keeps_a_way_to_sign_in(app, provider, password_set):
    link("google", "g1")
    client = signed_in_client(app)
    db.session.scalar(db.select(User)).password_set = password_set
    db.session.commit()

    client.post("/settings/disconnect/google", base_url=HTTPS)

    linked = db.session.scalar(db.select(db.func.count()).select_from(OAuth))
    assert linked == (0 if password_set else 1)
