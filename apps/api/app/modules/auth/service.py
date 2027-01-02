"""Registration, login, and everything that changes how someone signs in."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.client_info import ClientInfo
from app.core.errors import FieldError, ValidationFailed
from app.core.jobs import Jobs
from app.core.rate_limit import Limit, RateLimiter
from app.core.security import (
    Actor,
    hash_password,
    hash_token,
    needs_rehash,
    new_token,
    verify_password,
)
from app.integrations.leaked_passwords import is_leaked
from app.modules.audit.service import AuditService
from app.modules.auth.exceptions import (
    EmailNotVerified,
    InvalidCredentials,
    InvalidToken,
    WrongPassword,
)
from app.modules.auth.models import AuthToken, TokenPurpose
from app.modules.auth.repository import TokenRepository
from app.modules.sessions.service import SessionService
from app.modules.users.avatars import enqueue_avatar_removal
from app.modules.users.models import User
from app.modules.users.service import UserService
from app.modules.workspaces.service import WorkspaceService, create_personal_workspace

MINUTE, HOUR = 60, 3600

REGISTER_PER_IP = Limit("register-ip", ((20, HOUR),))
# Every other request that sends an email to an address somebody typed in.
EMAILS_PER_IP = Limit("auth-email-ip", ((20, HOUR),))
EMAILS_PER_ADDRESS = Limit("auth-email", ((3, 15 * MINUTE), (10, 24 * HOUR)))
TOKENS_PER_IP = Limit("auth-token-ip", ((30, 15 * MINUTE),))
LOGIN_PER_IP = Limit("login-ip", ((60, 15 * MINUTE),))
# Guessing from one place soon means long waits. The limit per account is much higher, because
# anyone could use it to lock the owner out.
LOGIN_PER_ACCOUNT_AND_IP = Limit(
    "login-account-ip", ((5, MINUTE), (10, 15 * MINUTE), (20, 2 * HOUR))
)
LOGIN_PER_ACCOUNT = Limit("login-account", ((100, HOUR),))
# Whoever finds an unlocked computer must not be able to guess the password there.
CONFIRM_PER_USER = Limit("confirm-password", ((5, MINUTE), (20, HOUR)))

VERIFICATION_LIFETIME = timedelta(hours=24)
RESET_LIFETIME = timedelta(hours=1)

VERIFICATION_EMAIL_TASK = "auth.send_verification_email"
ACCOUNT_EXISTS_EMAIL_TASK = "auth.send_account_exists_email"
RESET_EMAIL_TASK = "auth.send_reset_email"
CHANGE_EMAIL_TASK = "auth.send_change_email"
NOTICE_EMAIL_TASK = "auth.send_notice_email"


class AuthService:
    def __init__(
        self,
        session: AsyncSession,
        *,
        users: UserService,
        sessions: SessionService,
        workspaces: WorkspaceService,
        audit: AuditService,
        limiter: RateLimiter,
        jobs: Jobs,
        check_leaked_passwords: bool = False,
    ) -> None:
        self._session = session
        self._check_leaked = check_leaked_passwords
        self._tokens = TokenRepository(session)
        self._users = users
        self._sessions = sessions
        self._workspaces = workspaces
        self._audit = audit
        self._limiter = limiter
        self._jobs = jobs

    async def register(
        self, *, email: str, password: str, display_name: str, client: ClientInfo
    ) -> None:
        """Does the same work whether or not the address is taken, so that nobody can find out.

        Only the owner of the address learns it, by email.
        """
        await self._limiter.hit(REGISTER_PER_IP, client.ip or "")
        await self._limiter.hit(EMAILS_PER_ADDRESS, email.casefold())
        await self._refuse_leaked(password)
        user_id = await self._users.register(
            email=email, password_hash=await hash_password(password), display_name=display_name
        )
        if user_id is None:
            self._audit.record("auth.register_existing", actor_id=None, client=client)
            self._jobs.enqueue(self._session, ACCOUNT_EXISTS_EMAIL_TASK, email)
        else:
            # Links from an earlier registration must not activate this one's password.
            await self._tokens.delete_all(user_id, TokenPurpose.VERIFY_EMAIL)
            self._audit.record("auth.registered", actor_id=user_id, client=client)
            self._jobs.enqueue(self._session, VERIFICATION_EMAIL_TASK, email)

    async def resend_verification(self, *, email: str, client: ClientInfo) -> None:
        await self._request_email(VERIFICATION_EMAIL_TASK, email, client)

    async def forgot_password(self, *, email: str, client: ClientInfo) -> None:
        await self._request_email(RESET_EMAIL_TASK, email, client)

    async def _request_email(self, task: str, email: str, client: ClientInfo) -> None:
        """The worker decides whether there is anything to send, so the response reveals nothing."""
        await self._limiter.hit(EMAILS_PER_IP, client.ip or "")
        await self._limiter.hit(EMAILS_PER_ADDRESS, email.casefold())
        self._jobs.enqueue(self._session, task, email)

    async def verify_email(self, *, token: str, client: ClientInfo) -> None:
        _, user = await self._consume(token, TokenPurpose.VERIFY_EMAIL, client)
        await self._activate(user)
        self._audit.record("auth.email_verified", actor_id=user.id, client=client)

    async def reset_password(self, *, token: str, password: str, client: ClientInfo) -> None:
        # Before the link is used up, so that it still works with another password.
        await self._refuse_leaked(password)
        _, user = await self._consume(token, TokenPurpose.RESET_PASSWORD, client)
        # The link arrived at the address, which is all that verification proves.
        await self._activate(user)
        await self._set_password(user, password, keep_session=None)
        self._audit.record("auth.password_reset", actor_id=user.id, client=client)

    async def confirm_email_change(self, *, token: str, client: ClientInfo) -> None:
        auth_token, user = await self._consume(token, TokenPurpose.CHANGE_EMAIL, client)
        old_email, new_email = user.email, auth_token.new_email
        if new_email is None or not await self._users.change_email(user, new_email):
            raise InvalidToken("This address belongs to another account now.")
        # A reset link sent to the old address must not work any more.
        await self._tokens.delete_all(user.id, TokenPurpose.RESET_PASSWORD)
        self._audit.record("auth.email_changed", actor_id=user.id, client=client)
        self._jobs.enqueue(self._session, NOTICE_EMAIL_TASK, old_email, "email_changed")

    async def login(
        self, *, email: str, password: str, client: ClientInfo, previous_token: str | None
    ) -> tuple[User, str]:
        """Return the user and the token for the session cookie."""
        ip, account = client.ip or "", email.casefold()
        await self._limiter.hit(LOGIN_PER_IP, ip)
        await self._limiter.hit(LOGIN_PER_ACCOUNT_AND_IP, account, ip)
        await self._limiter.hit(LOGIN_PER_ACCOUNT, account)

        user = await self._users.get_by_email(email)
        valid = await verify_password(password, user.password_hash if user else None)
        if user is None or not valid:
            await self._audit.record_failure(
                "auth.login_failed", actor_id=user.id if user else None, client=client
            )
            raise InvalidCredentials("The email address or password is wrong.")
        await self._limiter.reset(LOGIN_PER_ACCOUNT_AND_IP, account, ip)
        if user.email_verified_at is None:
            # Only revealed to someone who knows the password.
            raise EmailNotVerified("Verify your email address first.")

        if needs_rehash(user.password_hash):
            user.password_hash = await hash_password(password)
        if previous_token is not None:
            await self._sessions.revoke(previous_token)
        token = self._sessions.start(user.id, client)
        self._audit.record("auth.login", actor_id=user.id, client=client)
        return user, token

    async def logout(self, *, token: str, client: ClientInfo) -> None:
        user_id = await self._sessions.revoke(token)
        if user_id is not None:
            self._audit.record("auth.logout", actor_id=user_id, client=client)

    async def change_password(
        self, actor: Actor, *, current: str, new: str, client: ClientInfo
    ) -> None:
        user = await self.confirm_password(actor, current, client)
        await self._refuse_leaked(new, "new_password")
        await self._set_password(user, new, keep_session=actor.session_id)
        self._audit.record("auth.password_changed", actor_id=user.id, client=client)

    async def request_email_change(
        self, actor: Actor, *, email: str, password: str, client: ClientInfo
    ) -> None:
        """Changes nothing until the link sent to the new address is used."""
        user = await self.confirm_password(actor, password, client)
        await self._limiter.hit(EMAILS_PER_ADDRESS, email.casefold())
        await self._tokens.delete_all(user.id, TokenPurpose.CHANGE_EMAIL)
        self._audit.record("auth.email_change_requested", actor_id=user.id, client=client)
        self._jobs.enqueue(self._session, CHANGE_EMAIL_TASK, str(user.id), email)

    async def delete_account(self, actor: Actor, *, password: str, client: ClientInfo) -> None:
        user = await self.confirm_password(actor, password, client)
        await self._workspaces.delete_for_account(user.id)
        await self._sessions.revoke_all(user.id)
        enqueue_avatar_removal(self._jobs, self._session, user)
        await self._users.delete(user.id)
        self._audit.record("account.deleted", actor_id=user.id, client=client)
        self._jobs.enqueue(self._session, NOTICE_EMAIL_TASK, user.email, "account_deleted")

    async def confirm_password(self, actor: Actor, password: str, client: ClientInfo) -> User:
        """Ask again before a change that could lock the owner out."""
        await self._limiter.hit(CONFIRM_PER_USER, str(actor.user_id))
        user = await self._users.require(actor.user_id)
        if not await verify_password(password, user.password_hash):
            await self._audit.record_failure(
                "auth.confirmation_failed", actor_id=user.id, client=client
            )
            raise WrongPassword("The password is wrong.")
        await self._limiter.reset(CONFIRM_PER_USER, str(actor.user_id))
        return user

    async def _consume(
        self, token: str, purpose: TokenPurpose, client: ClientInfo
    ) -> tuple[AuthToken, User]:
        await self._limiter.hit(TOKENS_PER_IP, client.ip or "")
        auth_token = await self._tokens.consume(hash_token(token), purpose)
        user = await self._users.get(auth_token.user_id) if auth_token else None
        if auth_token is None or user is None:
            raise InvalidToken("This link has expired or was already used.")
        return auth_token, user

    async def _activate(self, user: User) -> None:
        if self._users.mark_email_verified(user):
            await create_personal_workspace(self._session, user)

    async def _refuse_leaked(self, password: str, field: str = "password") -> None:
        if self._check_leaked and await is_leaked(password):
            message = (
                "This password appeared in a data breach, so others may try it. Choose another."
            )
            raise ValidationFailed(
                message,
                code="password_leaked",
                errors=[
                    FieldError(pointer=f"/body/{field}", code="password_leaked", message=message)
                ],
            )

    async def _set_password(
        self, user: User, password: str, *, keep_session: uuid.UUID | None
    ) -> None:
        """Signs out everyone else: the old password may have been stolen."""
        user.password_hash = await hash_password(password)
        await self._tokens.delete_all(user.id, TokenPurpose.RESET_PASSWORD)
        await self._sessions.revoke_all(user.id, keep=keep_session)
        self._jobs.enqueue(self._session, NOTICE_EMAIL_TASK, user.email, "password_changed")


def issue_token(
    session: AsyncSession,
    user_id: uuid.UUID,
    purpose: TokenPurpose,
    lifetime: timedelta,
    *,
    new_email: str | None = None,
) -> str:
    token = new_token()
    TokenRepository(session).add(
        AuthToken(
            user_id=user_id,
            purpose=purpose,
            token_hash=hash_token(token),
            new_email=new_email,
            expires_at=datetime.now(UTC) + lifetime,
        )
    )
    return token
