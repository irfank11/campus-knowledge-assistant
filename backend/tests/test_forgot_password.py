from app.core.security import create_password_reset_token, decode_password_reset_token


def test_forgot_password_flow(client):
    # Register a student user first
    email = "irfan.student@college.edu"
    client.post(
        "/api/auth/register",
        json={"name": "Irfan Khan", "email": email, "password": "OldPassword123!"},
    )

    # 1. Request reset link for existing user
    res = client.post("/api/auth/forgot-password", json={"email": email})
    assert res.status_code == 200
    data = res.json()
    assert "reset_token" in data
    reset_token = data["reset_token"]

    # 2. Reset password using the token
    res_reset = client.post(
        "/api/auth/reset-password",
        json={"token": reset_token, "new_password": "NewSecretPass456!"},
    )
    assert res_reset.status_code == 200
    assert "successfully reset" in res_reset.json()["message"]

    # 3. Log in with the newly reset password
    res_login = client.post(
        "/api/auth/login",
        json={"email": email, "password": "NewSecretPass456!"},
    )
    assert res_login.status_code == 200
    assert "access_token" in res_login.json()


def test_invalid_reset_token(client):
    res = client.post(
        "/api/auth/reset-password",
        json={"token": "invalid.jwt.token", "new_password": "NewSecretPass456!"},
    )
    assert res.status_code == 400
    assert "Invalid or expired" in res.json()["detail"]


def test_token_encode_decode():
    email = "teststudent@college.edu"
    token = create_password_reset_token(email, expires_minutes=5)
    decoded_email = decode_password_reset_token(token)
    assert decoded_email == email
