from sqlalchemy import select

from abyss import db
from abyss.models import WatchEntry


def login(client, username, password, next_url=""):
    return client.post(
        "/login",
        data={"username": username, "password": password, "next": next_url},
        follow_redirects=False,
    )


def test_registration_login_and_open_redirect_protection(client):
    # Register new user
    res = client.post(
        "/register",
        data={"username": "new_otaku", "password": "password123", "confirmation": "password123"},
        follow_redirects=False,
    )
    assert res.status_code == 302

    # Logout and test case-insensitive duplicate registration rejection
    client.post("/logout")
    dup = client.post(
        "/register",
        data={"username": "NEW_OTAKU", "password": "password123", "confirmation": "password123"},
        follow_redirects=True,
    )
    assert "已被使用" in dup.get_data(as_text=True)

    # Open redirect attempt is ignored and redirected safely to home
    res = login(client, "alice", "password123", next_url="//evil.example/phish")
    assert res.status_code == 302
    assert res.headers["Location"].endswith("/")


def test_admin_rbac_and_guest_gates(client):
    # Guest blocked from library, report, admin
    for path in ("/library", "/profile/report", "/admin/"):
        r = client.get(path, follow_redirects=False)
        assert r.status_code == 302
        assert "/login" in r.headers["Location"]

    # Normal user gets 403 on /admin/
    login(client, "alice", "password123")
    r_user = client.get("/admin/")
    assert r_user.status_code == 403

    # Admin gets 200 on /admin/
    client.post("/logout")
    login(client, "admin_user", "adminpass123")
    r_admin = client.get("/admin/")
    assert r_admin.status_code == 200
    assert "Bangumi 官方归档管理控制台" in r_admin.get_data(as_text=True)


def test_strict_per_user_watch_entry_isolation(seeded_app):
    client_a = seeded_app.test_client()
    client_b = seeded_app.test_client()

    login(client_a, "alice", "password123")
    login(client_b, "bob", "password123")

    # Alice adds anime 1001 with score 10
    r = client_a.post(
        "/library/entries",
        data={"anime_id": "1001", "status": "done", "score": "10", "notes": "Alice secret note"},
        follow_redirects=True,
    )
    assert r.status_code == 200
    assert "Alice secret note" in r.get_data(as_text=True)

    # Bob's library must NOT show Alice's note or entry
    bob_lib = client_b.get("/library").get_data(as_text=True)
    assert "Alice secret note" not in bob_lib

    # Bob attempting to delete anime 1001 must NOT delete Alice's entry
    client_b.post("/library/entries/1001/delete", follow_redirects=True)
    with seeded_app.app_context():
        alice_entries = db.session.scalars(select(WatchEntry)).all()
        assert len(alice_entries) == 1
        assert alice_entries[0].notes == "Alice secret note"


def test_csrf_enforced_when_enabled(csrf_app):
    c = csrf_app.test_client()
    # POST without CSRF token must return 400
    res = c.post("/register", data={"username": "csrf_test", "password": "password123", "confirmation": "password123"})
    assert res.status_code == 400
