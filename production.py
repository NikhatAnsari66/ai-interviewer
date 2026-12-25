"""Production launch configuration and startup validation."""

import os


PLACEHOLDER_VALUES = ("paste_your", "replace_with", "change-this")


def is_placeholder(value):
    """Return whether a secret contains an obvious example value."""
    return not value or any(marker in str(value).lower() for marker in PLACEHOLDER_VALUES)


def validate_launch_environment():
    """Return startup configuration errors for a public deployment."""
    if os.getenv("APP_ENV", "development").lower() != "production":
        return []

    required = (
        "GROQ_API_KEY",
        "BEY_API_KEY",
        "AUTH_SECRET",
        "APP_BASE_URL",
    )
    errors = []
    for name in required:
        if is_placeholder(os.getenv(name, "")):
            errors.append(f"Set {name} to a real production value.")
    base_url = os.getenv("APP_BASE_URL", "")
    if base_url and not base_url.startswith("https://"):
        errors.append("APP_BASE_URL must use HTTPS in production.")
    if not os.getenv("DATABASE_URL", "").startswith(("postgres://", "postgresql://")):
        errors.append("DATABASE_URL must point to managed PostgreSQL in production.")
    if is_placeholder(os.getenv("SMTP_HOST", "")):
        errors.append("SMTP_HOST must be configured for account email delivery.")
    if is_placeholder(os.getenv("SMTP_FROM", "")):
        errors.append("SMTP_FROM must be configured for account email delivery.")
    if is_placeholder(os.getenv("STRIPE_PAYMENT_LINK", "")):
        errors.append("STRIPE_PAYMENT_LINK must be configured for paid checkout.")
    return errors
