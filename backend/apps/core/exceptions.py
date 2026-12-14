from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.db.models import ProtectedError, RestrictedError
from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler


class UpgradeRequired(APIException):
    """Raised when the cafe's plan does not include a feature or a limit is reached."""

    status_code = status.HTTP_403_FORBIDDEN
    default_code = "upgrade_required"
    default_detail = "Your current plan does not include this. Please upgrade your subscription."

    def __init__(self, detail=None, feature=None, limit=None):
        super().__init__(detail)
        self.feature = feature
        self.limit = limit


class Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "conflict"
    default_detail = "This action conflicts with the current state. Refresh and try again."


class BusinessError(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_code = "business_rule"
    default_detail = "This action is not allowed."


def api_exception_handler(exc, context):
    if isinstance(exc, DjangoValidationError):
        exc = ValidationError(exc.message_dict if hasattr(exc, "message_dict") else exc.messages)
    if isinstance(exc, (ProtectedError, RestrictedError)):
        return Response(
            {"detail": "This record is in use by other records, so it cannot be deleted. Deactivate it instead.",
             "code": "in_use"}, status=status.HTTP_409_CONFLICT)
    if isinstance(exc, IntegrityError):
        return Response(
            {"detail": "This record conflicts with an existing one (duplicate or already in use).", "code": "conflict"},
            status=status.HTTP_409_CONFLICT,
        )
    response = exception_handler(exc, context)
    if response is None:
        return None
    data = response.data
    if isinstance(exc, APIException):
        code = getattr(exc, "default_code", "error")
        if isinstance(exc.detail, (list, dict)) and not isinstance(data, dict):
            data = {"detail": data}
        if isinstance(exc, ValidationError) and isinstance(data, dict) and "detail" not in data:
            first = next(iter(data.values()), None)
            msg = first[0] if isinstance(first, list) and first and isinstance(first[0], str) else None
            data = {"detail": str(msg) if msg else "Please correct the highlighted fields.", "errors": data, "code": "invalid"}
        elif isinstance(data, dict):
            data.setdefault("code", exc.get_codes() if isinstance(exc.get_codes(), str) else code)
        if isinstance(exc, UpgradeRequired):
            data["feature"] = exc.feature
            data["limit"] = exc.limit
            data["code"] = "upgrade_required"
    response.data = data
    return response
