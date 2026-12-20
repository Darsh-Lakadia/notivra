from app.core.errors import PermissionDenied, Unauthenticated, ValidationFailed


class InvalidCredentials(Unauthenticated):
    default_code = "invalid_credentials"


class EmailNotVerified(PermissionDenied):
    default_code = "email_not_verified"


class WrongPassword(PermissionDenied):
    """Not a 401: the session itself is fine."""

    default_code = "wrong_password"


class InvalidToken(ValidationFailed):
    default_code = "invalid_token"
