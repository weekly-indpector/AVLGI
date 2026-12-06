"""Lambda handler for Authentication, Registration, Email Verification, and Password flows."""

import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict

from backend.models.schemas import (
    ROLE_MEMBER,
    STATUS_ACTIVE,
    STATUS_PENDING_APPROVAL,
    STATUS_PENDING_VERIFICATION,
    compute_avatar_color,
    compute_initials,
    serialize_user,
    validate_registration_payload,
)
from backend.services.auth_service import auth_service
from backend.services.db_service import db
from backend.services.http_utils import (
    authenticate_request,
    get_method_and_path,
    json_response,
    parse_body,
    wing_lookup_map,
)
from backend.services.logger import log_event


def _next_member_id() -> str:
    existing = db.list_users()
    max_num = 0
    for u in existing:
        mid = u.get("member_id") or ""
        m = re.match(r"^AVLGI-M-(\d+)$", mid)
        if m:
            max_num = max(max_num, int(m.group(1)))
    return f"AVLGI-M-{max_num + 1:03d}"


def lambda_handler(event: Dict[str, Any], context: Any = None) -> Dict[str, Any]:
    method, path = get_method_and_path(event)
    if method == "OPTIONS":
        return json_response(200, {"ok": True})

    body = parse_body(event)

    try:
        # POST /api/auth/register
        if method == "POST" and path.endswith("/register"):
            ok, errors = validate_registration_payload(body)
            if not ok:
                return json_response(400, {"error": " ".join(errors), "errors": errors})

            email = body["email"].strip().lower()
            if db.get_user_by_email(email):
                return json_response(409, {"error": "An account with this email already exists."})

            wing = db.get_wing(body["wing_id"].strip())
            if not wing:
                return json_response(400, {"error": "Selected wing does not exist."})

            now = datetime.now(timezone.utc).isoformat()
            user_id = f"USR-{uuid.uuid4().hex[:10].upper()}"
            member_id = _next_member_id()
            full_name = body["full_name"].strip()

            auth_res = auth_service.sign_up(
                email=email, password=body["password"], user_id=user_id, auto_verify=False
            )

            user_item = {
                "user_id": user_id,
                "member_id": member_id,
                "full_name": full_name,
                "initials": compute_initials(full_name),
                "avatar_color": compute_avatar_color(user_id),
                "email": email,
                "phone": body["phone"].strip(),
                "instagram_id": (body.get("instagram_id") or "").strip(),
                "facebook_id": (body.get("facebook_id") or "").strip(),
                "linkedin_id": (body.get("linkedin_id") or "").strip(),
                "occupation": body["occupation"].strip(),
                "wing_id": wing["wing_id"],
                "wing_name": wing["name"],
                "role": ROLE_MEMBER,
                "status": STATUS_PENDING_VERIFICATION,
                "email_verified": False,
                "bio": (body.get("bio") or "").strip(),
                "reports_to": wing.get("wing_admin_id", ""),
                "is_demo_seed": False,
                "account_source": "SELF_REGISTERED",
                "created_at": now,
                "updated_at": now,
            }
            db.put_user(user_item)
            log_event(
                "INFO",
                "auth_lambda",
                "REGISTER",
                f"New member registration {member_id} ({wing['name']})",
                actor_id=user_id,
            )
            return json_response(
                201,
                {
                    "message": "Registration successful. Please verify your email address.",
                    "user": serialize_user(user_item, viewer=user_item, wing_name=wing["name"]),
                    "verification_required": True,
                    "demo_verification_code": auth_res.get("verification_code"),
                },
            )

        # POST /api/auth/verify-email
        if method == "POST" and path.endswith("/verify-email"):
            email = (body.get("email") or "").strip().lower()
            code = (body.get("code") or "").strip()
            if not email or not code:
                return json_response(400, {"error": "Email and verification code are required."})
            auth_service.confirm_sign_up(email, code)
            user = db.get_user_by_email(email)
            if not user:
                return json_response(404, {"error": "User record not found."})
            new_status = (
                STATUS_ACTIVE
                if user.get("status") == STATUS_ACTIVE
                else STATUS_PENDING_APPROVAL
            )
            updated = db.update_user(
                user["user_id"],
                {
                    "email_verified": True,
                    "status": new_status,
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                },
            )
            log_event(
                "INFO",
                "auth_lambda",
                "VERIFY_EMAIL",
                f"Email verified for {email}; status is now {new_status}",
                actor_id=user["user_id"],
            )
            return json_response(
                200,
                {
                    "message": "Email verified! Your registration is now pending Wing Admin approval.",
                    "status": new_status,
                    "user": serialize_user(updated or user, viewer=user),
                },
            )

        # POST /api/auth/resend-verification
        if method == "POST" and path.endswith("/resend-verification"):
            email = (body.get("email") or "").strip().lower()
            if not email:
                return json_response(400, {"error": "Email is required."})
            code = auth_service.resend_verification(email)
            return json_response(
                200,
                {
                    "message": "Verification code re-sent.",
                    "demo_verification_code": None if code == "SENT_VIA_COGNITO_EMAIL" else code,
                },
            )

        # POST /api/auth/login
        if method == "POST" and path.endswith("/login"):
            email = (body.get("email") or "").strip().lower()
            password = body.get("password") or ""
            if not email or not password:
                return json_response(400, {"error": "Email and password are required."})

            try:
                token, _ = auth_service.authenticate(email, password)
            except PermissionError as exc:
                if str(exc) == "EMAIL_NOT_VERIFIED":
                    return json_response(
                        403,
                        {
                            "error": "Please verify your email address before logging in.",
                            "code": "EMAIL_NOT_VERIFIED",
                        },
                    )
                return json_response(403, {"error": str(exc)})
            except ValueError as exc:
                return json_response(401, {"error": str(exc)})

            user = db.get_user_by_email(email)
            if not user:
                return json_response(404, {"error": "User profile not found in AVLGI_Users."})

            status = user.get("status")
            if status == STATUS_PENDING_VERIFICATION:
                return json_response(
                    403,
                    {
                        "error": "Please verify your email address first.",
                        "code": "EMAIL_NOT_VERIFIED",
                    },
                )
            if status == STATUS_PENDING_APPROVAL:
                return json_response(
                    403,
                    {
                        "error": "Your email is verified, and your account is awaiting Wing Admin or Super Admin approval.",
                        "code": "PENDING_APPROVAL",
                    },
                )
            if status != STATUS_ACTIVE:
                return json_response(
                    403,
                    {
                        "error": f"Account is currently {status.lower()}. Contact your administrator.",
                        "code": status,
                    },
                )

            wings = wing_lookup_map()
            log_event(
                "INFO",
                "auth_lambda",
                "LOGIN",
                f"User {user['user_id']} ({user['role']}) logged in.",
                actor_id=user["user_id"],
            )
            return json_response(
                200,
                {
                    "token": token,
                    "user": serialize_user(
                        user, viewer=user, wing_name=wings.get(user.get("wing_id", ""), "")
                    ),
                },
            )

        # POST /api/auth/forgot-password
        if method == "POST" and path.endswith("/forgot-password"):
            email = (body.get("email") or "").strip().lower()
            if not email:
                return json_response(400, {"error": "Email address is required."})
            code = auth_service.forgot_password(email)
            return json_response(
                200,
                {
                    "message": "Password reset code sent to your registered email.",
                    "demo_reset_code": None if code == "SENT_VIA_COGNITO_EMAIL" else code,
                },
            )

        # POST /api/auth/reset-password
        if method == "POST" and path.endswith("/reset-password"):
            email = (body.get("email") or "").strip().lower()
            code = (body.get("code") or "").strip()
            new_password = body.get("new_password") or ""
            if not email or not code or not new_password:
                return json_response(
                    400, {"error": "Email, reset code, and new password are required."}
                )
            auth_service.confirm_forgot_password(email, code, new_password)
            log_event("INFO", "auth_lambda", "RESET_PASSWORD", f"Password reset for {email}")
            return json_response(200, {"message": "Password has been reset successfully."})

        # POST /api/auth/change-password
        if method == "POST" and path.endswith("/change-password"):
            actor, err = authenticate_request(event)
            if err:
                return err
            current_pw = body.get("current_password") or ""
            new_pw = body.get("new_password") or ""
            if not current_pw or not new_pw:
                return json_response(
                    400, {"error": "Current password and new password are required."}
                )
            auth_service.change_password(actor["email"], current_pw, new_pw)
            log_event(
                "INFO",
                "auth_lambda",
                "CHANGE_PASSWORD",
                "Password changed by user.",
                actor_id=actor["user_id"],
            )
            return json_response(200, {"message": "Password changed successfully."})

        # GET /api/auth/me
        if method == "GET" and path.endswith("/me"):
            actor, err = authenticate_request(event)
            if err:
                return err
            wings = wing_lookup_map()
            return json_response(
                200,
                {
                    "user": serialize_user(
                        actor, viewer=actor, wing_name=wings.get(actor.get("wing_id", ""), "")
                    )
                },
            )

        return json_response(404, {"error": f"Auth route not found: {method} {path}"})
    except ValueError as exc:
        return json_response(400, {"error": str(exc)})
    except Exception as exc:
        log_event("ERROR", "auth_lambda", "UNHANDLED_ERROR", str(exc))
        return json_response(500, {"error": "Internal authentication error."})
