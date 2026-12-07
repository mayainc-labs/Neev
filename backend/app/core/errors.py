"""Business errors. The API returns them as HTTP 4xx responses."""


class BusinessRuleError(Exception):
    """A request breaks a business rule (HTTP 422)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class PermissionDeniedError(Exception):
    """The user does not have the necessary permission (HTTP 403)."""
