from pydantic import BaseModel, EmailStr, Field

from app.modules.users.schemas import DisplayName, ExistingPassword, Password


class RegisterRequest(BaseModel):
    email: EmailStr
    password: Password
    display_name: DisplayName


class TokenRequest(BaseModel):
    """The token from a link in an email."""

    token: str = Field(min_length=1, max_length=128)


class EmailRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(TokenRequest):
    password: Password


class LoginRequest(BaseModel):
    email: EmailStr
    password: ExistingPassword


class ChangePasswordRequest(BaseModel):
    current_password: ExistingPassword
    new_password: Password


class ChangeEmailRequest(BaseModel):
    email: EmailStr
    password: ExistingPassword


class DeleteAccountRequest(BaseModel):
    password: ExistingPassword
