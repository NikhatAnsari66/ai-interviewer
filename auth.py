"""Account storage and Streamlit authentication screens."""

import hashlib
import hmac
import json
import os
import re
import secrets
import smtplib
import sqlite3
from contextlib import closing
from email.message import EmailMessage
from pathlib import Path

import streamlit as st

from database import connect, execute, fetchall, fetchone
from monitoring import log_event


AUTH_DB_PATH = Path(__file__).with_name("users.db")
PASSWORD_ITERATIONS = 600_000
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _initialize_database():
    """Create account and interview tables in the configured database."""
    postgres = os.getenv("DATABASE_URL", "").startswith(("postgres://", "postgresql://"))
    if postgres:
        users_ddl = """
            CREATE TABLE IF NOT EXISTS users (
                email TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                password_salt BYTEA NOT NULL,
                password_hash BYTEA NOT NULL,
                email_verified BOOLEAN NOT NULL DEFAULT FALSE,
                marketing_consent BOOLEAN NOT NULL DEFAULT FALSE,
                created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """
        history_ddl = """
            CREATE TABLE IF NOT EXISTS interview_history (
                id BIGSERIAL PRIMARY KEY,
                email TEXT NOT NULL,
                role TEXT NOT NULL,
                result_json TEXT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """
    else:
        users_ddl = """
            CREATE TABLE IF NOT EXISTS users (
                email TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                password_salt BLOB NOT NULL,
                password_hash BLOB NOT NULL,
                email_verified INTEGER NOT NULL DEFAULT 0,
                marketing_consent INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """
        history_ddl = """
            CREATE TABLE IF NOT EXISTS interview_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL,
                role TEXT NOT NULL,
                result_json TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """
    with connect() as connection:
        execute(connection, users_ddl, commit=True)
        execute(connection, history_ddl, commit=True)
        if postgres:
            execute(connection, "ALTER TABLE users ADD COLUMN IF NOT EXISTS email_verified BOOLEAN NOT NULL DEFAULT FALSE", commit=True)
            execute(connection, "ALTER TABLE users ADD COLUMN IF NOT EXISTS marketing_consent BOOLEAN NOT NULL DEFAULT FALSE", commit=True)
        else:
            with connect() as connection:
                columns = {
                    row[1] for row in fetchall(connection, "PRAGMA table_info(users)", ())
                }
                if "email_verified" not in columns:
                    execute(connection, "ALTER TABLE users ADD COLUMN email_verified INTEGER NOT NULL DEFAULT 0", commit=True)
                if "marketing_consent" not in columns:
                    execute(connection, "ALTER TABLE users ADD COLUMN marketing_consent INTEGER NOT NULL DEFAULT 0", commit=True)


def _password_hash(password, salt):
    """Derive a slow hash so stored passwords cannot be read directly."""
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS
    )


def register_user(name, email, password, marketing_consent=False):
    """Validate and save one new account, returning its normalized email."""
    name = name.strip()
    email = email.strip().lower()
    if not name or len(name) > 80:
        raise ValueError("Enter your name (up to 80 characters).")
    if not EMAIL_PATTERN.fullmatch(email):
        raise ValueError("Enter a valid email address.")
    if len(password) < 8 or len(password) > 128:
        raise ValueError("Use a password between 8 and 128 characters.")

    salt = secrets.token_bytes(16)
    password_hash = _password_hash(password, salt)
    _initialize_database()
    try:
        with connect() as connection:
            execute(
                connection,
                "INSERT INTO users (email, name, password_salt, password_hash, marketing_consent) VALUES (?, ?, ?, ?, ?)",
                (email, name, salt, password_hash, marketing_consent),
                commit=True,
            )
    except Exception as error:
        raise ValueError("An account with this email already exists.") from error
    log_event("account_created")
    return email


def authenticate_user(email, password):
    """Return the normalized email only when the saved password matches."""
    email = email.strip().lower()
    if not EMAIL_PATTERN.fullmatch(email) or not password or len(password) > 128:
        return None
    _initialize_database()
    with connect() as connection:
        row = fetchone(connection, "SELECT password_salt, password_hash, email_verified FROM users WHERE email = ?", (email,))
    if row is None:
        _password_hash(password, bytes(16))
        return None
    salt, expected_hash, email_verified = row
    if os.getenv("APP_ENV", "development").lower() == "production" and not email_verified:
        return None
    actual_hash = _password_hash(password, salt)
    return email if hmac.compare_digest(actual_hash, expected_hash) else None


def save_interview_history(email, role, result):
    """Save a scorecard for a signed-in user without storing resume text."""
    if not email:
        return
    _initialize_database()
    with connect() as connection:
        execute(
            connection,
            "INSERT INTO interview_history (email, role, result_json) VALUES (?, ?, ?)",
            (email.strip().lower(), role[:120], json.dumps(result, ensure_ascii=False)),
            commit=True,
        )


def get_interview_history(email, limit=5):
    """Return recent scorecards for a signed-in user."""
    if not email:
        return []
    _initialize_database()
    with connect() as connection:
        rows = fetchall(
            connection,
            "SELECT role, result_json, created_at FROM interview_history WHERE email = ? ORDER BY id DESC LIMIT ?",
            (email.strip().lower(), limit),
        )
    history = []
    for role, result_json, created_at in rows:
        try:
            result = json.loads(result_json)
        except json.JSONDecodeError:
            continue
        history.append({"role": role, "result": result, "created_at": created_at})
    return history


def delete_account(email):
    """Delete a user's interview history and account after confirmation."""
    email = email.strip().lower()
    _initialize_database()
    with connect() as connection:
        execute(connection, "DELETE FROM interview_history WHERE email = ?", (email,), commit=False)
        execute(connection, "DELETE FROM users WHERE email = ?", (email,), commit=True)


def create_password_reset_token(email):
    """Create a short-lived signed reset token for a known account."""
    email = email.strip().lower()
    _initialize_database()
    with connect() as connection:
        row = fetchone(connection, "SELECT email FROM users WHERE email = ?", (email,))
    if not row:
        return None
    secret = os.getenv("AUTH_SECRET", os.getenv("SECRET_KEY", "change-this-auth-secret"))
    payload = f"reset:{email}:{int(__import__('time').time()) // 900}"
    signature = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}:{signature}".replace(" ", "")


def create_email_verification_token(email):
    """Create a short-lived signed email-verification token."""
    email = email.strip().lower()
    secret = os.getenv("AUTH_SECRET", os.getenv("SECRET_KEY", "change-this-auth-secret"))
    payload = f"verify:{email}:{int(__import__('time').time()) // 900}"
    signature = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}:{signature}"


def verify_email(email, token):
    """Verify an email when the signed token is valid."""
    email = email.strip().lower()
    expected = create_email_verification_token(email)
    if not hmac.compare_digest(token, expected):
        raise ValueError("This verification link is invalid or expired.")
    _initialize_database()
    with connect() as connection:
        execute(connection, "UPDATE users SET email_verified = ? WHERE email = ?", (True, email), commit=True)


def send_email_verification(email):
    """Send a verification link through configured SMTP."""
    token = create_email_verification_token(email)
    host = os.getenv("SMTP_HOST", "")
    if not host:
        return
    message = EmailMessage()
    message["Subject"] = "Verify your AI Interviewer account"
    message["From"] = os.getenv("SMTP_FROM", "AI Interviewer <no-reply@example.com>")
    message["To"] = email.strip().lower()
    base_url = os.getenv("APP_BASE_URL", "http://localhost:8501").rstrip("/")
    link = f"{base_url}/?view=verify&token={token}&email={email.strip().lower()}"
    message.set_content(f"Verify your AI Interviewer account: {link}\n\nThis link expires shortly.")
    with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=20) as smtp:
        smtp.starttls()
        smtp.login(os.getenv("SMTP_USER", ""), os.getenv("SMTP_PASSWORD", ""))
        smtp.send_message(message)


def reset_password(email, password, token):
    """Validate a reset token and replace the account password."""
    email = email.strip().lower()
    if len(password) < 8 or len(password) > 128:
        raise ValueError("Use a password between 8 and 128 characters.")
    expected = create_password_reset_token(email)
    if not expected or not hmac.compare_digest(token, expected):
        raise ValueError("This password reset link is invalid or expired.")
    salt = secrets.token_bytes(16)
    password_hash = _password_hash(password, salt)
    with connect() as connection:
        execute(
            connection,
            "UPDATE users SET password_salt = ?, password_hash = ? WHERE email = ?",
            (salt, password_hash, email),
            commit=True,
        )


def send_password_reset_email(email):
    """Send a reset link when SMTP is configured and return a neutral status."""
    token = create_password_reset_token(email)
    host = os.getenv("SMTP_HOST", "")
    if token and host:
        message = EmailMessage()
        message["Subject"] = "Reset your AI Interviewer password"
        message["From"] = os.getenv("SMTP_FROM", "AI Interviewer <no-reply@example.com>")
        message["To"] = email.strip().lower()
        base_url = os.getenv("APP_BASE_URL", "http://localhost:8501").rstrip("/")
        link = f"{base_url}/?view=reset&token={token}&email={email.strip().lower()}"
        message.set_content(f"Use this link to reset your password: {link}\n\nThis link expires shortly.")
        with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=20) as smtp:
            smtp.starttls()
            smtp.login(os.getenv("SMTP_USER", ""), os.getenv("SMTP_PASSWORD", ""))
            smtp.send_message(message)


def _apply_auth_styles():
    """Give the account screens the landing page's blue-and-white look."""
    st.markdown(
        """
        <style>
        [data-testid="stAppViewContainer"] {
            --text-color: #0f172a;
            --background-color: #f8fbff;
            --secondary-background-color: #fff;
            background: linear-gradient(135deg, #f3f8ff 0%, #fff 58%, #f8fbff 100%);
            color: #0f172a;
        }
        [data-testid="stMainBlockContainer"] {
            max-width: 1120px;
            padding-top: 2rem;
            padding-bottom: 3rem;
        }
        [data-testid="stHeader"] { background: transparent; }
        [data-testid="stMain"] h1,
        [data-testid="stMain"] label,
        [data-testid="stMain"] [data-testid="stWidgetLabel"] {
            color: #0f172a;
        }
        [data-testid="stMain"] [data-testid="stCaptionContainer"] {
            color: #64748b;
        }
        [data-testid="stForm"] {
            padding: 1.7rem;
            border: 1px solid #dbe3ef;
            border-radius: 16px;
            background: #fff;
            box-shadow: 0 20px 54px rgba(15, 23, 42, .10);
        }
        [data-testid="stForm"] input {
            color: #0f172a;
            background: #fff;
        }
        [data-testid="stForm"] button[kind="primary"],
        button[kind="primary"] {
            background: #2563eb;
            border-color: #2563eb;
        }
        [data-testid="stMain"] button:not([kind="primary"]) {
            color: #1e293b;
            background: #fff;
            border-color: #e2e8f0;
        }
        .auth-brand {
            display: flex;
            align-items: center;
            gap: 10px;
            color: #0f172a;
            font-size: 1.15rem;
            font-weight: 800;
        }
        .auth-brand-mark {
            display: grid;
            width: 36px;
            height: 36px;
            place-items: center;
            border-radius: 10px;
            background: #2563eb;
            box-shadow: 0 8px 20px rgba(37, 99, 235, .18);
        }
        .auth-brand-mark svg { width: 20px; height: 20px; }
        .auth-panel {
            min-height: 390px;
            padding: 2.2rem;
            border: 1px solid #dbeafe;
            border-radius: 20px;
            background: linear-gradient(145deg, #eff6ff, #fff 72%);
        }
        .auth-panel h2 { color: #0f172a; font-size: 1.8rem; margin-bottom: .8rem; }
        .auth-panel p, .auth-panel li { color: #475569; line-height: 1.7; }
        .auth-panel ul { padding-left: 1.2rem; }
        @media (max-width: 700px) {
            [data-testid="stForm"] { padding: 1rem; }
            .auth-panel { min-height: auto; padding: 1.5rem; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _show_auth_intro(is_signup):
    """Show the account page's brand and matching feature panel."""
    title = "Create a stronger first impression." if is_signup else "Your next interview starts here."
    detail = (
        "Create your free account to begin personalized interview practice."
        if is_signup
        else "Sign in to continue practicing with questions tailored to your role and resume."
    )
    st.markdown(
        """
        <div class="auth-brand">
            <span class="auth-brand-mark">
                <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                    <path d="M7.5 7.5h9v9h-9z" stroke="white" stroke-width="1.7"/>
                    <path d="M12 3v4.5M12 16.5V21M3 12h4.5M16.5 12H21"
                          stroke="white" stroke-width="1.7" stroke-linecap="round"/>
                    <circle cx="12" cy="12" r="2" fill="white"/>
                </svg>
            </span>
            AI Interviewer
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(
        f"""
        <div class="auth-panel">
            <h2>{title}</h2>
            <p>{detail}</p>
            <ul>
                <li>Practice with personalized interview questions</li>
                <li>Choose video or text interview mode</li>
                <li>Get focused feedback and a clear next step</li>
            </ul>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _start_demo():
    """Open the interview directly in guest demo mode."""
    st.query_params.clear()
    st.query_params["view"] = "interview"
    st.query_params["demo"] = "1"
    st.rerun()


def _open_view(view):
    """Navigate to the requested account screen."""
    st.query_params.clear()
    st.query_params["view"] = view
    st.rerun()


def _enter_interview(email):
    """Save the authenticated account in this browser session."""
    st.session_state.authenticated_email = email
    st.query_params.clear()
    st.query_params["view"] = "interview"
    st.rerun()


def render_login():
    """Render the login form and validate credentials against saved accounts."""
    _apply_auth_styles()
    left, right = st.columns([1, 1], gap="large")
    with left:
        _show_auth_intro(False)
    with right:
        st.title("Welcome back")
        st.caption("Sign in to your AI Interviewer account.")
        with st.form("login_form"):
            email = st.text_input("Email address")
            password = st.text_input(
                "Password", type="password"
            )
            submitted = st.form_submit_button(
                "Log in", type="primary", use_container_width=True
            )
        if submitted:
            try:
                account_email = authenticate_user(email, password)
            except Exception:
                st.error("Sign-in is temporarily unavailable. Please try again.")
            else:
                if account_email:
                    _enter_interview(account_email)
                else:
                    st.error("The email or password is incorrect.")
        if st.button("Create an account", use_container_width=True):
            _open_view("signup")
        if st.button("Try Demo", use_container_width=True):
            _start_demo()
        if st.button("Reset password"):
            _open_view("reset")
        if st.button("Back to home", key="login_home"):
            st.query_params.clear()
            st.rerun()


def render_signup():
    """Render the account creation form and save a new account."""
    _apply_auth_styles()
    left, right = st.columns([1, 1], gap="large")
    with left:
        _show_auth_intro(True)
    with right:
        st.title("Create your account")
        st.caption("It only takes a moment to get started.")
        with st.form("signup_form"):
            name = st.text_input("Full name")
            email = st.text_input("Email address")
            password = st.text_input(
                "Password (8+ characters)", type="password"
            )
            confirmation = st.text_input(
                "Confirm password", type="password"
            )
            marketing_consent = st.checkbox("I agree to receive marketing communications.")
            terms_accepted = st.checkbox("I agree to the Terms of Service and Privacy Policy.")
            submitted = st.form_submit_button(
                "Create account", type="primary", use_container_width=True
            )
        if submitted:
            if not terms_accepted:
                st.error("Please accept the Terms of Service and Privacy Policy.")
            elif password != confirmation:
                st.error("Your passwords do not match.")
            else:
                try:
                    account_email = register_user(name, email, password, marketing_consent)
                except ValueError as error:
                    st.error(str(error))
                except Exception:
                    st.error("Account creation is temporarily unavailable. Please try again.")
                else:
                    if os.getenv("APP_ENV", "development").lower() == "production":
                        try:
                            send_email_verification(account_email)
                        except Exception:
                            pass
                        st.success("Account created. Check your email to verify it before signing in.")
                    else:
                        _enter_interview(account_email)
        if st.button("Already have an account? Log in", use_container_width=True):
            _open_view("login")
        if st.button("Try Demo", use_container_width=True):
            _start_demo()
        if st.button("Back to home", key="signup_home"):
            st.query_params.clear()
            st.rerun()


def render_email_verification():
    """Verify account ownership using a signed email link."""
    email = st.query_params.get("email") or ""
    token = st.query_params.get("token") or ""
    if email and token:
        try:
            verify_email(email, token)
        except ValueError as error:
            st.error(str(error))
        except Exception:
            st.error("Verification is temporarily unavailable.")
        else:
            st.success("Your email has been verified. You can now log in.")
    else:
        st.error("This verification link is incomplete.")
    if st.button("Back to login"):
        _open_view("login")


def render_password_reset():
    """Render the password-reset form using an email and signed reset token."""
    st.title("Reset password")
    request_email = st.text_input("Request reset for email address")
    if st.button("Send reset link"):
        try:
            send_password_reset_email(request_email)
        except Exception:
            pass
        st.success("If this account exists and email delivery is configured, a reset link has been sent.")

    email_default = st.query_params.get("email") or ""
    token_default = st.query_params.get("token") or ""
    email = st.text_input("Email address", value=email_default)
    token = st.text_input("Reset token", value=token_default, type="password")
    password = st.text_input("New password", type="password")
    confirmation = st.text_input("Confirm new password", type="password")
    if st.button("Update password", type="primary"):
        if password != confirmation:
            st.error("Your passwords do not match.")
        else:
            try:
                reset_password(email, password, token)
            except ValueError as error:
                st.error(str(error))
            except Exception:
                st.error("Password reset is temporarily unavailable.")
            else:
                st.success("Your password was updated. You can now log in.")
    if st.button("Back to login"):
        _open_view("login")
