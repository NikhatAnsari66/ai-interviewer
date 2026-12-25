"""Optional hosted payment links and plan-limit helpers."""

import os


def get_plan(email=None):
    """Read a plan override from environment or return the free plan."""
    plan = os.getenv("DEFAULT_PAID_EMAILS", "")
    if email and email.strip().lower() in {
        item.strip().lower() for item in plan.split(",") if item.strip()
    }:
        return "premium"
    return "free"


def get_checkout_url():
    """Return a configured Stripe hosted Checkout or Payment Link URL."""
    return os.getenv("STRIPE_PAYMENT_LINK", "").strip()


def get_plan_limit(email=None):
    """Return the configured daily limit for the current plan."""
    try:
        free_limit = max(1, int(os.getenv("DAILY_INTERVIEW_LIMIT", "5")))
        paid_limit = max(free_limit, int(os.getenv("PREMIUM_DAILY_LIMIT", "100")))
    except ValueError:
        free_limit, paid_limit = 5, 100
    return paid_limit if get_plan(email) == "premium" else free_limit
