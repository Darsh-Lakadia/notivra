"""Emails about accounts. The link is created here, so its token never passes through the queue."""

import uuid
from typing import Literal

from celery import shared_task

from app.core.config import Settings, get_settings
from app.core.db import Database
from app.core.worker import bridge, get_worker_database
from app.integrations.email import EMAIL_TASK_OPTIONS, Email, send_email
from app.modules.auth.models import TokenPurpose
from app.modules.auth.repository import TokenRepository
from app.modules.auth.service import (
    ACCOUNT_EXISTS_EMAIL_TASK,
    CHANGE_EMAIL_TASK,
    NOTICE_EMAIL_TASK,
    RESET_EMAIL_TASK,
    RESET_LIFETIME,
    VERIFICATION_EMAIL_TASK,
    VERIFICATION_LIFETIME,
    issue_token,
)
from app.modules.users.service import UserService

type Notice = Literal["password_changed", "email_changed", "account_deleted"]


def _send(email: Email | None) -> None:
    if email is not None:
        send_email(get_settings(), email)


@shared_task(name=VERIFICATION_EMAIL_TASK, **EMAIL_TASK_OPTIONS)
def send_verification_email(address: str) -> None:
    _send(bridge.run(prepare_verification_email(get_worker_database(), get_settings(), address)))


@shared_task(name=RESET_EMAIL_TASK, **EMAIL_TASK_OPTIONS)
def send_reset_email(address: str) -> None:
    _send(bridge.run(prepare_reset_email(get_worker_database(), get_settings(), address)))


@shared_task(name=CHANGE_EMAIL_TASK, **EMAIL_TASK_OPTIONS)
def send_change_email(user_id: str, address: str) -> None:
    _send(
        bridge.run(
            prepare_change_email(get_worker_database(), get_settings(), uuid.UUID(user_id), address)
        )
    )


@shared_task(name=ACCOUNT_EXISTS_EMAIL_TASK, **EMAIL_TASK_OPTIONS)
def send_account_exists_email(address: str) -> None:
    _send(account_exists_email(get_settings(), address))


@shared_task(name=NOTICE_EMAIL_TASK, **EMAIL_TASK_OPTIONS)
def send_notice_email(address: str, notice: Notice) -> None:
    _send(notice_email(get_settings(), address, notice))


@shared_task(name="auth.delete_ended_tokens", ignore_result=True)
def delete_ended_tokens() -> None:
    async def run() -> None:
        async with get_worker_database().unit_of_work() as session:
            await TokenRepository(session).delete_ended()

    bridge.run(run())


# In every link the token comes after the "#", so that it is never sent to a server or written to
# its logs.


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
            action_url=f"{settings.web_origin}/verify-email#token={token}",
            footnote="The link works once, for 24 hours. Did not sign up? Ignore this email.",
        )


async def prepare_reset_email(database: Database, settings: Settings, address: str) -> Email | None:
    """None when there is no account with this address."""
    async with database.unit_of_work() as session:
        user = await UserService(session).get_by_email(address)
        if user is None:
            return None
        token = issue_token(session, user.id, TokenPurpose.RESET_PASSWORD, RESET_LIFETIME)
        return Email(
            to=user.email,
            subject=f"Reset your {settings.app_name} password",
            paragraphs=(f"Hi {user.display_name},", "Choose a new password with this link."),
            action_label="Reset password",
            action_url=f"{settings.web_origin}/reset-password#token={token}",
            footnote=(
                "The link works once, for 1 hour. Did not ask for it? Ignore this email. "
                "Your password stays the same."
            ),
        )


async def prepare_change_email(
    database: Database, settings: Settings, user_id: uuid.UUID, address: str
) -> Email | None:
    """Tells the owner of a taken address, and never the person who asked."""
    async with database.unit_of_work() as session:
        users = UserService(session)
        user, owner = await users.get(user_id), await users.get_by_email(address)
        if user is None:
            return None
        if owner is not None and owner.email_verified_at is not None:
            return account_exists_email(settings, address)
        token = issue_token(
            session,
            user.id,
            TokenPurpose.CHANGE_EMAIL,
            VERIFICATION_LIFETIME,
            new_email=address,
        )
        return Email(
            to=address,
            subject=f"Confirm your new email address for {settings.app_name}",
            paragraphs=(
                f"Hi {user.display_name},",
                f"Confirm that you want to log in with {address} from now on.",
            ),
            action_label="Confirm email address",
            action_url=f"{settings.web_origin}/confirm-email#token={token}",
            footnote="The link works once, for 24 hours. Did not ask for it? Ignore this email.",
        )


def account_exists_email(settings: Settings, address: str) -> Email:
    return Email(
        to=address,
        subject=f"You already have a {settings.app_name} account",
        paragraphs=("Someone tried to use this email address, but it already has an account.",),
        action_label="Log in",
        action_url=f"{settings.web_origin}/login",
        footnote="If this was not you, ignore this email. Your account has not changed.",
    )


def notice_email(settings: Settings, address: str, notice: Notice) -> Email:
    """Sent after a sensitive change, so that the owner notices if it was somebody else."""
    subject, text, label, path = {
        "password_changed": (
            f"Your {settings.app_name} password was changed",
            "Your password was changed, and your other devices were logged out.",
            "Reset password",
            "/forgot-password",
        ),
        "email_changed": (
            f"Your {settings.app_name} email address was changed",
            "Your account now uses another email address. This one no longer works for logging in.",
            "Log in",
            "/login",
        ),
        "account_deleted": (
            f"Your {settings.app_name} account was deleted",
            "Your account and your personal workspace were deleted.",
            f"Open {settings.app_name}",
            "/",
        ),
    }[notice]
    return Email(
        to=address,
        subject=subject,
        paragraphs=(text,),
        action_label=label,
        action_url=f"{settings.web_origin}{path}",
        footnote="If this was not you, someone else may have had access to your account.",
    )
