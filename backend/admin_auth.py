import base64
import hashlib
import hmac
import ipaddress
import secrets
from datetime import datetime, timedelta, timezone
from getpass import getpass
from typing import Optional

from fastapi import HTTPException, Request, Response
from sqlalchemy import text

from database import SessionLocal

SESSION_COOKIE = "sccu_admin_session"
SESSION_TTL = timedelta(hours=8)
SCRYPT_N = 1 << 14
SCRYPT_R = 8
SCRYPT_P = 1


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    password_hash = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=64,
    )
    return "$".join(
        (
            "scrypt",
            str(SCRYPT_N),
            str(SCRYPT_R),
            str(SCRYPT_P),
            base64.urlsafe_b64encode(salt).decode("ascii"),
            base64.urlsafe_b64encode(password_hash).decode("ascii"),
        )
    )


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algorithm, n, r, p, salt_value, expected_value = stored_hash.split("$")
        if algorithm != "scrypt":
            return False
        salt = base64.urlsafe_b64decode(salt_value.encode("ascii"))
        expected = base64.urlsafe_b64decode(expected_value.encode("ascii"))
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(expected),
        )
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def _allowed_origins() -> set[str]:
    import os

    configured = os.getenv("ADMIN_ALLOWED_ORIGINS")
    if configured:
        return {origin.strip().rstrip("/") for origin in configured.split(",") if origin.strip()}
    return {
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
    }


def require_same_origin(request: Request) -> None:
    origin = request.headers.get("origin", "").rstrip("/")
    if origin not in _allowed_origins():
        raise HTTPException(status_code=403, detail="Request origin is not allowed.")


def get_client_ip(request: Request) -> Optional[str]:
    host = request.client.host if request.client else None
    if not host:
        return None
    try:
        return str(ipaddress.ip_address(host))
    except ValueError:
        return None


def get_current_admin(request: Request) -> dict:
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        require_same_origin(request)

    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="Admin sign-in required.")

    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    try:
        with SessionLocal() as session:
            row = session.execute(
                text("""
                    SELECT u.id, u.email, u.full_name, u.role, u.department_id
                    FROM admin_sessions s
                    JOIN admin_users u ON u.id = s.admin_user_id
                    WHERE s.refresh_token_hash = :token_hash
                      AND s.revoked_at IS NULL
                      AND s.expires_at > now()
                      AND u.is_active = true
                """),
                {"token_hash": token_hash},
            ).mappings().first()
    except Exception as error:
        raise HTTPException(status_code=503, detail="Admin authentication storage is unavailable.") from error

    if not row:
        raise HTTPException(status_code=401, detail="Admin session is invalid or expired.")
    return dict(row)


def create_session(
    admin_id: str,
    request: Request,
    response: Response,
) -> None:
    import os

    token = secrets.token_urlsafe(48)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    client_ip = get_client_ip(request)
    with SessionLocal() as session:
        session.execute(text("DELETE FROM admin_sessions WHERE expires_at <= now() OR revoked_at IS NOT NULL"))
        session.execute(
            text("""
                INSERT INTO admin_sessions
                    (admin_user_id, refresh_token_hash, ip_address, user_agent, expires_at)
                VALUES
                    (CAST(:admin_id AS uuid), :token_hash, CAST(:ip AS inet), :user_agent, :expires_at)
            """),
            {
                "admin_id": admin_id,
                "token_hash": token_hash,
                "ip": client_ip,
                "user_agent": request.headers.get("user-agent", "")[:500],
                "expires_at": datetime.now(timezone.utc) + SESSION_TTL,
            },
        )
        session.commit()

    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True,
        secure=os.getenv("ADMIN_COOKIE_SECURE", "false").lower() == "true",
        samesite="strict",
        path="/api",
    )


def revoke_session(request: Request, response: Response) -> None:
    import os

    token = request.cookies.get(SESSION_COOKIE)
    if token:
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        with SessionLocal() as session:
            session.execute(
                text("""
                    UPDATE admin_sessions
                    SET revoked_at = now()
                    WHERE refresh_token_hash = :token_hash AND revoked_at IS NULL
                """),
                {"token_hash": token_hash},
            )
            session.commit()
    response.delete_cookie(
        key=SESSION_COOKIE,
        path="/api",
        httponly=True,
        secure=os.getenv("ADMIN_COOKIE_SECURE", "false").lower() == "true",
        samesite="strict",
    )


def create_first_admin() -> None:
    email = input("Admin email: ").strip().lower()
    full_name = input("Admin full name: ").strip()
    if not email or "@" not in email or not full_name:
        raise SystemExit("A valid email and non-empty full name are required.")

    password = getpass("Password (minimum 12 characters): ")
    confirmation = getpass("Confirm password: ")
    if len(password) < 12:
        raise SystemExit("Password must contain at least 12 characters.")
    if password != confirmation:
        raise SystemExit("Passwords do not match.")

    with SessionLocal() as session:
        exists = session.execute(
            text("SELECT 1 FROM admin_users WHERE lower(email) = :email"),
            {"email": email},
        ).first()
        if exists:
            raise SystemExit("An admin account with that email already exists.")

        admins_exist = session.execute(text("SELECT 1 FROM admin_users LIMIT 1")).first()
        role = "super_admin"
        department_id = None
        if admins_exist:
            print("Roles: dept_admin, officer, analyst, super_admin")
            role = input("Role [analyst]: ").strip() or "analyst"
            if role not in {"dept_admin", "officer", "analyst", "super_admin"}:
                raise SystemExit("Invalid admin role.")
            if role in {"dept_admin", "officer"}:
                department_id = input("Department ID: ").strip()
                if not department_id.isdigit():
                    raise SystemExit("A numeric department ID is required for this role.")
        session.execute(
            text("""
                INSERT INTO admin_users (email, password_hash, full_name, role, department_id)
                VALUES (:email, :password_hash, :full_name, CAST(:role AS admin_role), :department_id)
            """),
            {
                "email": email,
                "password_hash": hash_password(password),
                "full_name": full_name,
                "role": role,
                "department_id": int(department_id) if department_id else None,
            },
        )
        session.commit()

    print(f"Admin account created with role: {role}")


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 2 or sys.argv[1] != "create-admin":
        raise SystemExit("Usage: python admin_auth.py create-admin")
    create_first_admin()
