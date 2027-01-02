from datetime import datetime, timezone
from uuid import uuid4

from app.utils.security import hash_password, verify_token

PADRE_ID = str(uuid4())


def _padre_row(**overrides):
    row = {
        "id": PADRE_ID,
        "nombre": "Ana",
        "apellido": "Lopez",
        "email": "ana@test.com",
        "password_hash": hash_password("secret123"),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    row.update(overrides)
    return row


def test_register_padre_issues_role_padre_token(client, fake_conn):
    # 1) SELECT por email -> no existe; 2) INSERT ... RETURNING *
    fake_conn.cursor_obj._results = [None, _padre_row()]

    response = client.post(
        "/auth_padres/register",
        json={"nombre": "Ana", "apellido": "Lopez", "email": "ana@test.com", "password": "secret123"},
    )

    assert response.status_code == 201
    token = response.json()["access_token"]
    payload = verify_token(token)
    assert payload["role"] == "padre"


def test_register_padre_rejects_duplicate_email(client, fake_conn):
    fake_conn.cursor_obj._results = [_padre_row()]

    response = client.post(
        "/auth_padres/register",
        json={"nombre": "Ana", "apellido": "Lopez", "email": "ana@test.com", "password": "secret123"},
    )

    assert response.status_code == 400


def test_login_padre_issues_role_padre_token(client, fake_conn):
    fake_conn.cursor_obj._results = [_padre_row()]

    response = client.post("/auth_padres/login", json={"email": "ana@test.com", "password": "secret123"})

    assert response.status_code == 200
    token = response.json()["access_token"]
    payload = verify_token(token)
    assert payload["role"] == "padre"


def test_login_padre_wrong_password(client, fake_conn):
    fake_conn.cursor_obj._results = [_padre_row()]

    response = client.post("/auth_padres/login", json={"email": "ana@test.com", "password": "wrong"})

    assert response.status_code == 401


def test_get_me_padre_rejects_child_token(client, child_token):
    response = client.get("/auth_padres/me", headers={"Authorization": f"Bearer {child_token}"})

    assert response.status_code == 403


def test_get_me_padre_success(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [_padre_row(), []]

    response = client.get("/auth_padres/me", headers={"Authorization": f"Bearer {padre_token}"})

    assert response.status_code == 200
    assert response.json()["email"] == "ana@test.com"


def test_update_me_padre_actualiza_solo_los_campos_enviados(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [_padre_row(nombre="Nuevo")]

    response = client.put(
        "/auth_padres/me",
        json={"nombre": "Nuevo"},
        headers={"Authorization": f"Bearer {padre_token}"},
    )

    assert response.status_code == 200
    assert response.json()["nombre"] == "Nuevo"
    update, params = fake_conn.cursor_obj.queries[-1]
    assert "UPDATE padres" in update
    assert "nombre = %s" in update
    assert "apellido" not in update
    assert params[0] == "Nuevo"
    assert params[-1] == "11111111-1111-1111-1111-111111111111"
    assert fake_conn.committed


def test_update_me_padre_sin_campos_da_400(client, fake_conn, padre_token):
    response = client.put(
        "/auth_padres/me",
        json={},
        headers={"Authorization": f"Bearer {padre_token}"},
    )

    assert response.status_code == 400
    assert not fake_conn.cursor_obj.queries
