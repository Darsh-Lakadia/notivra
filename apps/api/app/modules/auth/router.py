from http import HTTPStatus

from fastapi import APIRouter, Request, Response

from app.core.client_info import ClientInfoDep
from app.core.config import Settings
from app.core.csrf import CSRF_COOKIE, SESSION_COOKIE
from app.core.security import csrf_token
from app.modules.auth.dependencies import ActorDep, AuthServiceDep
from app.modules.auth.schemas import (
    CurrentUser,
    LoginRequest,
    RegisterRequest,
    ResendVerificationRequest,
    VerifyEmailRequest,
)
from app.modules.auth.sessions import ABSOLUTE_LIFETIME

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", operation_id="register", status_code=HTTPStatus.ACCEPTED)
async def register(body: RegisterRequest, service: AuthServiceDep, client: ClientInfoDep) -> None:
    """Always answers the same. The email says whether the address already had an account."""
    await service.register(
        email=body.email, password=body.password, display_name=body.display_name, client=client
    )


@router.post("/verify-email", operation_id="verifyEmail", status_code=HTTPStatus.NO_CONTENT)
async def verify_email(
    body: VerifyEmailRequest, service: AuthServiceDep, client: ClientInfoDep
) -> None:
    await service.verify_email(token=body.token, client=client)


@router.post(
    "/resend-verification", operation_id="resendVerification", status_code=HTTPStatus.ACCEPTED
)
async def resend_verification(
    body: ResendVerificationRequest, service: AuthServiceDep, client: ClientInfoDep
) -> None:
    """Always answers the same, even if there is no such account."""
    await service.resend_verification(email=body.email, client=client)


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
    response.delete_cookie(SESSION_COOKIE)
    response.delete_cookie(CSRF_COOKIE)


@router.get("/me", operation_id="getCurrentUser")
async def me(actor: ActorDep, service: AuthServiceDep) -> CurrentUser:
    return CurrentUser.model_validate(await service.current_user(actor))
