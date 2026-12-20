from enferno.extensions import db
from enferno.user.models import User


def _make_user(email):
    db.session.add(User(email=email, password="unused", active=True))
    db.session.commit()
    return email


def _roles(email):
    db.session.expire_all()
    user = db.session.execute(db.select(User).filter_by(email=email)).scalar_one()
    return [r.name for r in user.roles]


def test_add_role_creates_missing_role_when_confirmed(app):
    email = _make_user("user@example.com")
    runner = app.test_cli_runner()

    declined = runner.invoke(
        args=["add-role", "-e", email, "-r", "editor"], input="n\n"
    )
    assert declined.exit_code == 1
    assert _roles(email) == []

    result = runner.invoke(args=["add-role", "-e", email, "-r", "editor"], input="y\n")
    assert result.exit_code == 0, result.output
    assert _roles(email) == ["editor"]


def test_add_role_rejects_unknown_user(app):
    result = app.test_cli_runner().invoke(
        args=["add-role", "-e", "nobody@example.com", "-r", "admin"]
    )
    assert result.exit_code == 1
    assert "does not exist" in result.output


def test_create_hides_and_confirms_password(app):
    result = app.test_cli_runner().invoke(
        args=["create", "-e", "new@example.com"], input="s3cret-pass\ns3cret-pass\n"
    )
    assert result.exit_code == 0, result.output
    assert "s3cret-pass" not in result.output
    assert db.session.execute(
        db.select(User).filter_by(email="new@example.com")
    ).scalar_one_or_none()
