"""Registration, email verification, login and logout."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.client_info import ClientInfo
from app.core.errors import Unauthenticated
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
from app.modules.audit.service import AuditService
from app.modules.auth.exceptions import EmailNotVerified, InvalidCredentials, InvalidToken
from app.modules.auth.models import TokenPurpose
from app.modules.auth.repository import TokenRepository
from app.modules.auth.sessions import SessionService
from app.modules.users.models import User
from app.modules.users.service import UserService

MINUTE, HOUR = 60, 3600

REGISTER_PER_IP = Limit("register-ip", ((20, HOUR),))
RESEND_PER_IP = Limit("resend-ip", ((20, HOUR),))
VERIFY_PER_IP = Limit("verify-ip", ((30, 15 * MINUTE),))
EMAILS_PER_ADDRESS = Limit("auth-email", ((3, 15 * MINUTE), (10, 24 * HOUR)))
LOGIN_PER_IP = Limit("login-ip", ((60, 15 * MINUTE),))
# Guessing from one place soon means long waits. The limit per account is much higher, because
# anyone could use it to lock the owner out.
LOGIN_PER_ACCOUNT_AND_IP = Limit(
    "login-account-ip", ((5, MINUTE), (10, 15 * MINUTE), (20, 2 * HOUR))
)
LOGIN_PER_ACCOUNT = Limit("login-account", ((100, HOUR),))

VERIFICATION_LIFETIME = timedelta(hours=24)

VERIFICATION_EMAIL_TASK = "auth.send_verification_email"
ACCOUNT_EXISTS_EMAIL_TASK = "auth.send_account_exists_email"


class AuthService:
    def __init__(
        self,
        session: AsyncSession,
        *,
        users: UserService,
        sessions: SessionService,
        audit: AuditService,
        limiter: RateLimiter,
        jobs: Jobs,
    ) -> None:
        self._session = session
        self._tokens = TokenRepository(session)
        self._users = users
        self._sessions = sessions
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
        """The worker decides whether there is anything to send, so the response reveals nothing."""
        await self._limiter.hit(RESEND_PER_IP, client.ip or "")
        await self._limiter.hit(EMAILS_PER_ADDRESS, email.casefold())
        self._jobs.enqueue(self._session, VERIFICATION_EMAIL_TASK, email)

    async def verify_email(self, *, token: str, client: ClientInfo) -> None:
        await self._limiter.hit(VERIFY_PER_IP, client.ip or "")
        user_id = await self._tokens.consume(hash_token(token), TokenPurpose.VERIFY_EMAIL)
        if user_id is None:
            raise InvalidToken("This link has expired or was already used.")
        await self._users.mark_email_verified(user_id)
        self._audit.record("auth.email_verified", actor_id=user_id, client=client)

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

    async def current_user(self, actor: Actor) -> User:
        user = await self._users.get(actor.user_id)
        if user is None:
            raise Unauthenticated("Sign in to continue.")
        return user


def issue_token(
    session: AsyncSession, user_id: uuid.UUID, purpose: TokenPurpose, lifetime: timedelta
) -> str:
    token = new_token()
    TokenRepository(session).add(
        user_id=user_id,
        purpose=purpose,
        token_hash=hash_token(token),
        expires_at=datetime.now(UTC) + lifetime,
    )
    return token
