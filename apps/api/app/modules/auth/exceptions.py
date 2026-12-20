from app.core.errors import PermissionDenied, Unauthenticated, ValidationFailed


class InvalidCredentials(Unauthenticated):
    default_code = "invalid_credentials"


class EmailNotVerified(PermissionDenied):
    default_code = "email_not_verified"


class InvalidToken(ValidationFailed):
    default_code = "invalid_token"
