from http import HTTPStatus

from fastapi import APIRouter, Request, Response

from app.core.client_info import ClientInfoDep
from app.core.config import Settings
from app.core.csrf import CSRF_COOKIE, SESSION_COOKIE
from app.core.security import csrf_token
from app.modules.auth.dependencies import AuthServiceDep
from app.modules.auth.schemas import (
    ChangeEmailRequest,
    ChangePasswordRequest,
    DeleteAccountRequest,
    EmailRequest,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenRequest,
)
from app.modules.sessions.dependencies import ActorDep
from app.modules.sessions.service import ABSOLUTE_LIFETIME
from app.modules.users.schemas import CurrentUser

router = APIRouter(prefix="/auth", tags=["auth"])
account_router = APIRouter(prefix="/users/me", tags=["account"])


@router.post("/register", operation_id="register", status_code=HTTPStatus.ACCEPTED)
async def register(body: RegisterRequest, service: AuthServiceDep, client: ClientInfoDep) -> None:
    """Always answers the same. The email says whether the address already had an account."""
    await service.register(
        email=body.email, password=body.password, display_name=body.display_name, client=client
    )


@router.post("/verify-email", operation_id="verifyEmail", status_code=HTTPStatus.NO_CONTENT)
async def verify_email(body: TokenRequest, service: AuthServiceDep, client: ClientInfoDep) -> None:
    await service.verify_email(token=body.token, client=client)


@router.post(
    "/resend-verification", operation_id="resendVerification", status_code=HTTPStatus.ACCEPTED
)
async def resend_verification(
    body: EmailRequest, service: AuthServiceDep, client: ClientInfoDep
) -> None:
    """Always answers the same, even if there is no such account."""
    await service.resend_verification(email=body.email, client=client)


@router.post("/forgot-password", operation_id="forgotPassword", status_code=HTTPStatus.ACCEPTED)
async def forgot_password(
    body: EmailRequest, service: AuthServiceDep, client: ClientInfoDep
) -> None:
    """Always answers the same, even if there is no such account."""
    await service.forgot_password(email=body.email, client=client)


@router.post("/reset-password", operation_id="resetPassword", status_code=HTTPStatus.NO_CONTENT)
async def reset_password(
    body: ResetPasswordRequest, service: AuthServiceDep, client: ClientInfoDep
) -> None:
    """Ends every session of the account."""
    await service.reset_password(token=body.token, password=body.password, client=client)


@router.post(
    "/confirm-email-change", operation_id="confirmEmailChange", status_code=HTTPStatus.NO_CONTENT
)
async def confirm_email_change(
    body: TokenRequest, service: AuthServiceDep, client: ClientInfoDep
) -> None:
    await service.confirm_email_change(token=body.token, client=client)


@router.post("/login", operation_id="login")
async def login(
    body: LoginRequest,
    service: AuthServiceDep,
    client: ClientInfoDep,
    request: Request,
    response: Response,
) -> CurrentUser:
    user, token = await service.login(
        email=body.email,
        password=body.password,
        client=client,
        previous_token=request.cookies.get(SESSION_COOKIE),
    )
    settings: Settings = request.app.state.settings
    # The browser keeps both for the longest possible session. The server decides when it ends.
    for name, value, http_only in (
        (SESSION_COOKIE, token, True),
        (CSRF_COOKIE, csrf_token(token), False),
    ):
        response.set_cookie(
            name,
            value,
            max_age=int(ABSOLUTE_LIFETIME.total_seconds()),
            secure=settings.secure_cookies,
            httponly=http_only,
            samesite="lax",
        )
    return CurrentUser.model_validate(user)


@router.post("/logout", operation_id="logout", status_code=HTTPStatus.NO_CONTENT)
async def logout(
    service: AuthServiceDep, client: ClientInfoDep, request: Request, response: Response
) -> None:
    """Also succeeds when the session has already ended."""
    if token := request.cookies.get(SESSION_COOKIE):
        await service.logout(token=token, client=client)
    _delete_cookies(response)


@account_router.post("/password", operation_id="changePassword", status_code=HTTPStatus.NO_CONTENT)
async def change_password(
    body: ChangePasswordRequest, actor: ActorDep, service: AuthServiceDep, client: ClientInfoDep
) -> None:
    """Ends every other session of the account."""
    await service.change_password(
        actor, current=body.current_password, new=body.new_password, client=client
    )


@account_router.post("/email", operation_id="changeEmail", status_code=HTTPStatus.ACCEPTED)
async def change_email(
    body: ChangeEmailRequest, actor: ActorDep, service: AuthServiceDep, client: ClientInfoDep
) -> None:
    """Sends a link to the new address. Always answers the same, even if it is taken."""
    await service.request_email_change(
        actor, email=body.email, password=body.password, client=client
    )


@account_router.post("/delete", operation_id="deleteAccount", status_code=HTTPStatus.NO_CONTENT)
async def delete_account(
    body: DeleteAccountRequest,
    actor: ActorDep,
    service: AuthServiceDep,
    client: ClientInfoDep,
    response: Response,
) -> None:
    """Permanent. A POST, because it needs the password in its body."""
    await service.delete_account(actor, password=body.password, client=client)
    _delete_cookies(response)


def _delete_cookies(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE)
    response.delete_cookie(CSRF_COOKIE)
