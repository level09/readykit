from types import SimpleNamespace

import pytest
from flask import session
from flask.testing import FlaskClient
from flask_security.utils import hash_password, verify_password

from enferno.extensions import db, mail
from enferno.services.workspace import (
    WorkspaceScoped,
    WorkspaceService,
    workspace_query,
)
from enferno.user.models import User


class WorkspaceRecord(db.Model, WorkspaceScoped):
    __tablename__ = "test_workspace_record"
    id = db.Column(db.Integer, primary_key=True)
    workspace_id = db.Column(db.Integer, db.ForeignKey("workspace.id"), nullable=False)


@pytest.fixture
def tenants(app, monkeypatch):
    class RequestClient(FlaskClient):
        def open(self, *args, **kwargs):
            # The database fixture holds an app context; real requests get a fresh one.
            with self.application.app_context():
                return super().open(*args, **kwargs)

    monkeypatch.setattr(app, "test_client_class", RequestClient)
    password = "correct horse battery staple"
    password_hash = hash_password(password)
    users = [
        User(email=f"{name}@example.com", password=password_hash, active=True)
        for name in ("owner", "other-owner", "member", "other-member")
    ]
    db.session.add_all(users)
    db.session.commit()
    owner, other_owner, member, other_member = users
    own = WorkspaceService.create_workspace("Own", owner)
    other = WorkspaceService.create_workspace("Other", other_owner)
    WorkspaceService.add_member(own.id, member)
    WorkspaceService.add_member(other.id, other_member)
    db.session.commit()

    def login(user):
        client = app.test_client()
        response = client.post(
            "/login", data={"email": user.email, "password": password}
        )
        assert response.status_code == 302
        assert response.location == "/dashboard", response.location
        return client

    client = login(owner)
    other_client = login(other_owner)
    for user_client, workspace in ((client, own), (other_client, other)):
        response = user_client.get(f"/api/workspace/{workspace.id}/stats")
        assert response.json == {"member_count": 2}, (
            response.status_code,
            response.location,
        )
    return SimpleNamespace(
        own=own,
        other=other,
        owner=owner,
        member=member,
        other_member=other_member,
        client=client,
        login=login,
    )


@pytest.mark.parametrize(
    "method,suffix,payload",
    [
        ("GET", "/stats", None),
        ("POST", "/members", {}),
        ("PUT", "", {"name": "Changed"}),
        ("POST", "/members/add", {}),
        ("PUT", "/members/{member_id}", {"role": "admin"}),
        ("DELETE", "/members/{member_id}", None),
    ],
)
def test_other_workspace_routes_reject_access(tenants, method, suffix, payload):
    suffix = suffix.format(member_id=tenants.other_member.id)
    response = tenants.client.open(
        f"/api/workspace/{tenants.other.id}{suffix}", method=method, json=payload
    )
    assert response.status_code == 403
    with tenants.client.session_transaction() as stored_session:
        assert stored_session["current_workspace_id"] == tenants.own.id
    db.session.expire_all()
    assert tenants.other.name == "Other"
    assert tenants.other_member.get_workspace_role(tenants.other.id) == "member"


@pytest.mark.parametrize("action", ["change_role", "remove_member"])
def test_foreign_record_id_cannot_be_used_in_own_workspace(tenants, action):
    prefix = f"/api/workspace/{tenants.own.id}"
    if action == "change_role":
        response = tenants.client.put(
            f"{prefix}/members/{tenants.other_member.id}", json={"role": "admin"}
        )
        assert response.status_code == 400
    else:
        response = tenants.client.delete(f"{prefix}/members/{tenants.other_member.id}")
        assert response.status_code == 400
    db.session.expire_all()
    assert tenants.other_member.get_workspace_role(tenants.other.id) == "member"


def test_member_can_read_own_data_but_cannot_write(tenants):
    client = tenants.login(tenants.member)
    prefix = f"/api/workspace/{tenants.own.id}"
    assert client.get(prefix + "/stats").json == {"member_count": 2}
    page = client.post(prefix + "/members", json={}).json
    members = page["items"]
    assert page["total"] == 2
    assert {member["user_id"] for member in members} == {
        tenants.owner.id,
        tenants.member.id,
    }
    assert client.put(prefix, json={"name": "Changed"}).status_code == 403
    assert client.post(prefix + "/members/add", json={}).status_code == 403
    assert (
        client.put(
            f"{prefix}/members/{tenants.owner.id}", json={"role": "member"}
        ).status_code
        == 403
    )
    assert client.delete(f"{prefix}/members/{tenants.owner.id}").status_code == 403


def test_revoked_membership_blocks_existing_session(tenants):
    client = tenants.login(tenants.member)
    prefix = f"/api/workspace/{tenants.own.id}"
    assert client.get(prefix + "/stats").status_code == 200
    WorkspaceService.remove_member(tenants.own.id, tenants.member.id)
    assert client.get(prefix + "/stats").status_code == 403
    assert client.post(prefix + "/members", json={}).status_code == 403
    for path in (
        "/workspace/",
        "/workspace/settings/",
        "/workspace/upgrade",
        "/workspace/billing",
    ):
        assert client.get(path).status_code == 403


def test_member_add_uses_authorized_workspace_not_request_body(tenants):
    response = tenants.client.post(
        f"/api/workspace/{tenants.own.id}/members/add",
        json={"email": "new@example.com", "workspace_id": tenants.other.id},
    )
    assert response.status_code == 200
    user = db.session.scalar(db.select(User).filter_by(email="new@example.com"))
    assert user.get_workspace_role(tenants.own.id) == "member"
    assert user.get_workspace_role(tenants.other.id) is None


def test_authorized_url_workspace_overrides_previous_selection(tenants):
    WorkspaceService.add_member(tenants.other.id, tenants.owner)
    db.session.commit()
    response = tenants.client.post(
        f"/api/workspace/{tenants.other.id}/members", json={}
    )
    assert response.status_code == 200
    members = {member["user_id"] for member in response.json["items"]}
    assert tenants.other_member.id in members
    assert tenants.member.id not in members
    with tenants.client.session_transaction() as stored_session:
        assert stored_session["current_workspace_id"] == tenants.other.id


def test_scoped_helpers_exclude_other_workspace_records(app, tenants):
    own_record = WorkspaceRecord(workspace_id=tenants.own.id)
    other_record = WorkspaceRecord(workspace_id=tenants.other.id)
    db.session.add_all([own_record, other_record])
    db.session.commit()
    with app.test_request_context():
        session["current_workspace_id"] = tenants.own.id
        assert WorkspaceRecord.for_current_workspace() == [own_record]
        assert WorkspaceRecord.get_by_id(own_record.id) is own_record
        assert WorkspaceRecord.get_by_id(other_record.id) is None
        assert db.session.scalars(workspace_query(WorkspaceRecord)).all() == [
            own_record
        ]


def test_scoped_helpers_do_not_return_data_without_workspace_context(app, tenants):
    record = WorkspaceRecord(workspace_id=tenants.own.id)
    db.session.add(record)
    db.session.commit()
    with app.test_request_context():
        assert WorkspaceRecord.get_by_id(record.id) is None
        with pytest.raises(ValueError, match="No workspace context"):
            WorkspaceRecord.for_current_workspace()


def test_adding_a_new_email_creates_an_unclaimed_invite(tenants, monkeypatch, app):
    monkeypatch.setitem(app.config, "MAIL_SERVER", "smtp.example.com")
    monkeypatch.setitem(app.config, "SECURITY_EMAIL_SENDER", "noreply@example.com")

    with mail.record_messages() as outbox:
        response = tenants.client.post(
            f"/api/workspace/{tenants.own.id}/members/add",
            json={"email": "new@example.com", "password": "chosen-by-admin"},
        )

    assert response.status_code == 200, response.json
    user = db.session.scalar(db.select(User).filter_by(email="new@example.com"))
    assert not user.password_set and not verify_password(
        "chosen-by-admin", user.password
    )
    assert user.get_workspace_role(tenants.own.id) == "member"
    assert [m.recipients for m in outbox] == [["new@example.com"]]


def test_adding_an_existing_email_adds_that_account(tenants):
    response = tenants.client.post(
        f"/api/workspace/{tenants.own.id}/members/add",
        json={"email": "Other-Member@example.com", "role": "admin"},
    )

    assert response.status_code == 200, response.json
    assert tenants.other_member.get_workspace_role(tenants.own.id) == "admin"
    assert db.session.scalar(db.select(db.func.count(User.id))) == 4
