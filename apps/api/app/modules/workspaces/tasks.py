import uuid
from datetime import UTC, datetime

from celery import shared_task

from app.core.config import Settings, get_settings
from app.core.db import Database
from app.core.worker import bridge, get_worker_database
from app.integrations.email import EMAIL_TASK_OPTIONS, Email, send_email
from app.modules.workspaces.repository import WorkspaceRepository
from app.modules.workspaces.service import DELETED_RETENTION, INVITATION_EMAIL_TASK


@shared_task(name=INVITATION_EMAIL_TASK, **EMAIL_TASK_OPTIONS)
def send_invitation_email(invitation_id: str) -> None:
    settings = get_settings()
    email = bridge.run(
        prepare_invitation_email(get_worker_database(), settings, uuid.UUID(invitation_id))
    )
    if email is not None:
        send_email(settings, email)


@shared_task(name="workspaces.delete_trashed", ignore_result=True)
def delete_trashed_workspaces() -> None:
    async def run() -> None:
        async with get_worker_database().unit_of_work() as session:
            await WorkspaceRepository(session).delete_trashed(datetime.now(UTC) - DELETED_RETENTION)

    bridge.run(run())


async def prepare_invitation_email(
    database: Database, settings: Settings, invitation_id: uuid.UUID
) -> Email | None:
    """None when the invitation was withdrawn in the meantime."""
    async with database.unit_of_work() as session:
        invitation = await WorkspaceRepository(session).get_invitation(invitation_id)
        if invitation is None:
            return None
        inviter = invitation.inviter.display_name if invitation.inviter else "Someone"
        workspace = invitation.workspace.name
        return Email(
            to=invitation.email,
            # Names may contain line breaks, which a subject must not.
            subject=" ".join(f"{inviter} invited you to {workspace}".split()),
            paragraphs=(
                f"{inviter} invited you to work together in {workspace} on {settings.app_name}.",
                f"Log in with {invitation.email}, or create an account with this address.",
            ),
            action_label="View invitation",
            action_url=f"{settings.web_origin}/invitations",
            footnote="The invitation is open for 7 days. Not interested? Ignore this email.",
        )
