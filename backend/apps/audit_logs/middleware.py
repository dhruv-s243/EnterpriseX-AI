import json
import logging

from .services import log_user_activity

logger = logging.getLogger(__name__)

MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _get_client_ip(request) -> str | None:
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


class AuditActivityMiddleware:
    """
    Captures mutating API calls under /api/ into UserActivityLog.
    Sensitive fields (passwords, tokens) are automatically redacted.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        raw_body = b""
        if request.method in MUTATING_METHODS and request.path.startswith("/api/"):
            raw_body = request.body[:4096]

        response = self.get_response(request)

        if (
            request.method in MUTATING_METHODS
            and request.path.startswith("/api/")
            and not request.path.startswith("/api/v1/health/")
        ):
            try:
                payload = {}
                if raw_body and "application/json" in (request.content_type or ""):
                    try:
                        parsed = json.loads(raw_body.decode("utf-8"))
                        if isinstance(parsed, dict):
                            payload = parsed
                    except (ValueError, UnicodeDecodeError):
                        payload = {"raw": "unparseable_json"}

                segments = [seg for seg in request.path.strip("/").split("/") if seg]
                resource_type = segments[2] if len(segments) > 2 else "api"
                actor_email = None
                if not getattr(request.user, "is_authenticated", False) and isinstance(payload, dict):
                    if isinstance(payload.get("email"), str):
                        actor_email = payload["email"].strip().lower()

                log_user_activity(
                    user=request.user,
                    actor_email=actor_email,
                    action=f"API_{request.method}",
                    resource_type=resource_type,
                    http_method=request.method,
                    path=request.path,
                    status_code=response.status_code,
                    ip_address=_get_client_ip(request),
                    metadata={"payload": payload},
                )
            except Exception:
                logger.exception("Failed to write user activity audit log for %s", request.path)

        return response
