from tests.conftest import register


def test_register_login_me(client):
    headers = register(client)
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "arpit@example.com"

    login = client.post("/api/auth/login", json={"email": "ARPIT@example.com", "password": "correct horse"})
    assert login.status_code == 200
    assert login.json()["user"]["display_name"] == "Arpit"


def test_duplicate_email_is_rejected_case_insensitively(client):
    register(client)
    r = client.post(
        "/api/auth/register", json={"email": "Arpit@Example.com", "password": "another one", "display_name": "x"}
    )
    assert r.status_code == 409


def test_wrong_password_and_unknown_email_look_the_same(client):
    register(client)
    wrong = client.post("/api/auth/login", json={"email": "arpit@example.com", "password": "nope nope"})
    unknown = client.post("/api/auth/login", json={"email": "who@example.com", "password": "nope nope"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_long_passwords_are_fully_significant(client):
    base = "x" * 100
    register(client, email="long@example.com", password=base + "A")
    r = client.post("/api/auth/login", json={"email": "long@example.com", "password": base + "B"})
    assert r.status_code == 401


def test_protected_routes_need_a_valid_token(client):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_short_password_rejected(client):
    r = client.post("/api/auth/register", json={"email": "a@example.com", "password": "short", "display_name": "A"})
    assert r.status_code == 422
