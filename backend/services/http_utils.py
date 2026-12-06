"""Shared Lambda Function URL HTTP utilities and RBAC authentication helpers."""

import json
import os
from typing import Any, Dict, Iterable, Optional, Tuple

from backend.models.schemas import (
    ROLE_SUPER_ADMIN,
    STATUS_ACTIVE,
)
from backend.services.auth_service import auth_service
from backend.services.db_service import db
from backend.services.logger import log_event


def json_response(status_code: int, body: Dict[str, Any]) -> Dict[str, Any]:
    headers: Dict[str, str] = {"Content-Type": "application/json"}
    # AWS Lambda Function URL CORS layer injects Access-Control-Allow-* headers automatically.
    # Returning duplicate CORS headers from Lambda causes browsers to reject responses.
    if not os.getenv("AWS_LAMBDA_FUNCTION_NAME"):
        headers.update(
            {
                "Access-Control-Allow-Origin": os.getenv("CORS_ALLOWED_ORIGIN", "*"),
                "Access-Control-Allow-Headers": "Content-Type,Authorization",
                "Access-Control-Allow-Methods": "GET,POST,PUT,PATCH,DELETE,OPTIONS",
            }
        )
    return {
        "statusCode": status_code,
        "headers": headers,
        "body": json.dumps(body, default=str),
    }


def parse_body(event: Dict[str, Any]) -> Dict[str, Any]:
    raw = event.get("body")
    if not raw:
        return {}
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def get_headers(event: Dict[str, Any]) -> Dict[str, str]:
    headers = event.get("headers") or {}
    return {str(k).lower(): str(v) for k, v in headers.items()}


def get_query_params(event: Dict[str, Any]) -> Dict[str, str]:
    params = event.get("queryStringParameters") or {}
    return {str(k): str(v) for k, v in params.items() if v is not None}


def get_method_and_path(event: Dict[str, Any]) -> Tuple[str, str]:
    rc = event.get("requestContext") or {}
    http_info = rc.get("http") or {}
    method = (
        http_info.get("method") or event.get("httpMethod") or "GET"
    ).upper()
    path = http_info.get("path") or event.get("rawPath") or event.get("path") or "/"
    return method, path


def authenticate_request(
    event: Dict[str, Any],
) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """Validate JWT token and return (user_dict, error_response)."""
    headers = get_headers(event)
    auth_header = headers.get("authorization", "")
    if not auth_header.startswith("Bearer "):
        return None, json_response(401, {"error": "Missing or invalid Authorization header."})

    token = auth_header[7:].strip()
    try:
        claims = auth_service.verify_token(token)
    except Exception as exc:
        return None, json_response(401, {"error": f"Authentication failed: {exc}"})

    user = None
    if claims.get("sub"):
        user = db.get_user(claims["sub"])
    if not user and claims.get("email"):
        user = db.get_user_by_email(claims["email"])

    if not user:
        return None, json_response(401, {"error": "Authenticated user profile not found."})

    if user.get("status") != STATUS_ACTIVE:
        return None, json_response(
            403,
            {
                "error": f"Account is not active (current status: {user.get('status')}).",
                "status": user.get("status"),
            },
        )
    return user, None


def require_roles(
    user: Dict[str, Any], allowed_roles: Iterable[str]
) -> Optional[Dict[str, Any]]:
    if user.get("role") not in set(allowed_roles):
        log_event(
            "WARNING",
            "rbac",
            "FORBIDDEN",
            f"User {user.get('user_id')} with role {user.get('role')} denied access.",
            actor_id=user.get("user_id"),
        )
        return json_response(403, {"error": "You do not have permission to perform this action."})
    return None


def wing_lookup_map() -> Dict[str, str]:
    return {w["wing_id"]: w["name"] for w in db.list_wings()}


def can_manage_wing(actor: Dict[str, Any], target_wing_id: str) -> bool:
    if actor.get("role") == ROLE_SUPER_ADMIN:
        return True
    return actor.get("role") == "WING_ADMIN" and actor.get("wing_id") == target_wing_id
