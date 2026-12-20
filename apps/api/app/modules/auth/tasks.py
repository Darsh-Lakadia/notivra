"""Emails about accounts. The link is created here, so its token never passes through the queue."""

import smtplib

from celery import shared_task

from app.core.config import Settings, get_settings
from app.core.db import Database
from app.core.worker import bridge, get_worker_database
from app.integrations.email import Email, send_email
from app.modules.auth.models import TokenPurpose
from app.modules.auth.service import (
    ACCOUNT_EXISTS_EMAIL_TASK,
    VERIFICATION_EMAIL_TASK,
    VERIFICATION_LIFETIME,
    issue_token,
)
from app.modules.users.service import UserService


@shared_task(
    name=VERIFICATION_EMAIL_TASK,
    ignore_result=True,
    autoretry_for=(smtplib.SMTPException, OSError),
    retry_backoff=10,
    max_retries=6,
)
def send_verification_email(address: str) -> None:
    settings = get_settings()
    email = bridge.run(prepare_verification_email(get_worker_database(), settings, address))
    if email is not None:
        send_email(settings, email)


@shared_task(
    name=ACCOUNT_EXISTS_EMAIL_TASK,
    ignore_result=True,
    autoretry_for=(smtplib.SMTPException, OSError),
    retry_backoff=10,
    max_retries=6,
)
def send_account_exists_email(address: str) -> None:
    settings = get_settings()
    send_email(settings, account_exists_email(settings, address))


async def prepare_verification_email(
    database: Database, settings: Settings, address: str
) -> Email | None:
    """None when there is no account waiting for verification."""
    async with database.unit_of_work() as session:
        user = await UserService(session).get_by_email(address)
        if user is None or user.email_verified_at is not None:
            return None
        token = issue_token(session, user.id, TokenPurpose.VERIFY_EMAIL, VERIFICATION_LIFETIME)
        return Email(
            to=user.email,
            subject=f"Verify your email address for {settings.app_name}",
            paragraphs=(
                f"Hi {user.display_name},",
                "Verify your email address to finish creating your account.",
            ),
            action_label="Verify email address",
            # After the "#", so that the token is never sent to a server or written to its logs.
            action_url=f"{settings.web_origin}/verify-email#token={token}",
            footnote="The link works once, for 24 hours. Did not sign up? Ignore this email.",
        )


def account_exists_email(settings: Settings, address: str) -> Email:
    return Email(
        to=address,
        subject=f"You already have a {settings.app_name} account",
        paragraphs=(
            "Someone tried to sign up with this email address, but it already has an account.",
        ),
        action_label="Log in",
        action_url=f"{settings.web_origin}/login",
        footnote="If this was not you, ignore this email. Your account has not changed.",
    )
