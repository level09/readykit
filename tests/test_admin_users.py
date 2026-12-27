import pytest
from flask import g
from flask_security.utils import hash_password, verify_password

from enferno.extensions import db
from enferno.user.models import Membership, User, Workspace

PASSWORD = "correct horse battery staple"


def _create_user(email, **fields):
    user = User(email=email, password=hash_password(PASSWORD), active=True, **fields)
    db.session.add(user)
    db.session.commit()
    return user


@pytest.fixture
def client(app):
    admin = _create_user("root@example.com", is_superadmin=True)
    client = app.test_client()
    client.post("/login", data={"email": admin.email, "password": PASSWORD})
    # The fixture's app context outlives the request and keeps its cached user.
    g.pop("_login_user", None)
    return client


def _workspaces(count):
    owner = db.session.scalar(db.select(User).filter_by(email="root@example.com"))
    workspaces = [
        Workspace(name=f"Team {i}", slug=f"team-{i}", owner_id=owner.id)
        for i in range(count)
    ]
    db.session.add_all(workspaces)
    db.session.commit()
    return [workspace.id for workspace in workspaces]


def _roles(user_id):
    db.session.expire_all()
    rows = db.session.scalars(db.select(Membership).filter_by(user_id=user_id))
    return {row.workspace_id: row.role for row in rows}


def _new_user(**fields):
    # The payload the Users page sends for a new user.
    return {
        "item": {
            "id": "",
            "name": "New",
            "email": "new@example.com",
            "username": "",
            "password": PASSWORD,
            "active": True,
            "is_superadmin": False,
            "workspace_ids": [],
            **fields,
        }
    }


def test_create_user_saves_email_password_and_workspaces(client):
    [workspace_id] = _workspaces(1)

    for email in ("one@example.com", "two@example.com"):
        response = client.post(
            "/api/user/", json=_new_user(email=email, workspace_ids=[workspace_id])
        )
        assert response.status_code == 200, response.text

        user = db.session.scalar(db.select(User).filter_by(email=email))
        assert verify_password(PASSWORD, user.password)
        assert _roles(user.id) == {workspace_id: "member"}


@pytest.mark.parametrize(
    "fields", [{"email": " "}, {"password": ""}, {"email": "ROOT@example.com"}]
)
def test_create_user_rejects_missing_or_duplicate_details(client, fields):
    response = client.post("/api/user/", json=_new_user(**fields))

    assert response.status_code == 400
    assert response.json["error"]
    assert db.session.scalar(db.select(db.func.count(User.id))) == 1


def test_editing_a_user_keeps_roles_and_every_workspace(client):
    workspace_ids = _workspaces(5)
    user = _create_user("lead@example.com")
    db.session.add_all(
        Membership(workspace_id=workspace_id, user_id=user.id, role="admin")
        for workspace_id in workspace_ids
    )
    db.session.commit()

    # The Users page sends the listed row back with the edited fields.
    items = client.get("/api/users").json["items"]
    item = next(item for item in items if item["email"] == "lead@example.com")
    assert sorted(item["workspace_ids"]) == workspace_ids
    response = client.post(f"/api/user/{user.id}", json={"item": {**item, "name": "L"}})

    assert response.status_code == 200, response.text
    assert _roles(user.id) == dict.fromkeys(workspace_ids, "admin")


def test_editing_workspaces_adds_and_removes_only_the_difference(client):
    kept, removed, added = _workspaces(3)
    user = _create_user("lead@example.com")
    db.session.add_all(
        Membership(workspace_id=workspace_id, user_id=user.id, role="admin")
        for workspace_id in (kept, removed)
    )
    db.session.commit()

    response = client.post(
        f"/api/user/{user.id}", json={"item": {"workspace_ids": [kept, added]}}
    )

    assert response.status_code == 200, response.text
    assert _roles(user.id) == {kept: "admin", added: "member"}


def test_promoting_a_user_with_two_superadmins_is_refused(client):
    _create_user("second@example.com", is_superadmin=True)
    user = _create_user("third@example.com")

    response = client.post(
        f"/api/user/{user.id}", json={"item": {"is_superadmin": True}}
    )

    assert response.status_code == 400
    assert "Only one super admin" in response.json["error"]
