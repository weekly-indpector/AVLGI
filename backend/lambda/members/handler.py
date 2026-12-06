"""Lambda handler for Member Directory, Profiles, Approvals, and Wing Admin management."""

import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List

from backend.models.schemas import (
    RECORD_TYPE_NOTIFICATION,
    ROLE_MEMBER,
    ROLE_SUPER_ADMIN,
    ROLE_WING_ADMIN,
    STATUS_ACTIVE,
    STATUS_INACTIVE,
    STATUS_PENDING_APPROVAL,
    STATUS_REJECTED,
    compute_avatar_color,
    compute_initials,
    serialize_user,
)
from backend.services.auth_service import auth_service
from backend.services.db_service import db
from backend.services.http_utils import (
    authenticate_request,
    can_manage_wing,
    get_method_and_path,
    get_query_params,
    json_response,
    parse_body,
    require_roles,
    wing_lookup_map,
)
from backend.services.logger import log_event


def _extract_id_and_action(path: str) -> tuple[str, str]:
    # Expected patterns:
    # /api/members
    # /api/members/pending
    # /api/members/wing-admin
    # /api/members/{id}
    # /api/members/{id}/approve | /reject | /status
    parts = [p for p in path.strip("/").split("/") if p]
    if "members" not in parts:
        return "", ""
    idx = parts.index("members")
    tail = parts[idx + 1 :]
    if not tail:
        return "", ""
    if len(tail) == 1:
        return tail[0], ""
    return tail[0], tail[1]


def _next_wing_admin_member_id() -> str:
    existing = db.list_users()
    max_num = 0
    for u in existing:
        m = re.match(r"^AVLGI-WA-(\d+)$", u.get("member_id") or "")
        if m:
            max_num = max(max_num, int(m.group(1)))
    return f"AVLGI-WA-{max_num + 1:02d}"


def lambda_handler(event: Dict[str, Any], context: Any = None) -> Dict[str, Any]:
    method, path = get_method_and_path(event)
    if method == "OPTIONS":
        return json_response(200, {"ok": True})

    actor, err = authenticate_request(event)
    if err:
        return err

    params = get_query_params(event)
    body = parse_body(event)
    wings = wing_lookup_map()
    target_id, action = _extract_id_and_action(path)

    try:
        # GET /api/members/pending
        if method == "GET" and target_id == "pending":
            role_err = require_roles(actor, [ROLE_SUPER_ADMIN, ROLE_WING_ADMIN])
            if role_err:
                return role_err
            users = db.list_users()
            pending = [u for u in users if u.get("status") == STATUS_PENDING_APPROVAL]
            if actor["role"] == ROLE_WING_ADMIN:
                pending = [u for u in pending if u.get("wing_id") == actor.get("wing_id")]
            pending.sort(key=lambda u: u.get("created_at", ""), reverse=True)
            return json_response(
                200,
                {
                    "items": [
                        serialize_user(u, viewer=actor, wing_name=wings.get(u.get("wing_id", ""), ""))
                        for u in pending
                    ],
                    "total": len(pending),
                },
            )

        # POST /api/members/wing-admin (Super Admin creates/replaces Wing Admin)
        if method == "POST" and target_id == "wing-admin":
            role_err = require_roles(actor, [ROLE_SUPER_ADMIN])
            if role_err:
                return role_err
            wing_id = (body.get("wing_id") or "").strip()
            full_name = (body.get("full_name") or "").strip()
            email = (body.get("email") or "").strip().lower()
            phone = (body.get("phone") or "").strip()
            occupation = (body.get("occupation") or "Wing Coordinator").strip()
            password = body.get("password") or "Avlgi@2026!"
            instagram_id = (body.get("instagram_id") or "").strip()
            facebook_id = (body.get("facebook_id") or "").strip()
            linkedin_id = (body.get("linkedin_id") or "").strip()

            wing = db.get_wing(wing_id)
            if not wing:
                return json_response(400, {"error": "Valid wing_id is required."})
            if len(full_name) < 2 or not email or len(phone) < 10:
                return json_response(400, {"error": "Full name, valid email, and phone are required."})
            if not instagram_id and not facebook_id:
                instagram_id = f"@{full_name.lower().replace(' ', '.')}.avlgi"
            if db.get_user_by_email(email):
                return json_response(409, {"error": "Email already registered."})

            # Deactivate previous Wing Admin if one exists for this wing
            old_admin_id = wing.get("wing_admin_id")
            if old_admin_id:
                old_admin = db.get_user(old_admin_id)
                if old_admin and old_admin.get("role") == ROLE_WING_ADMIN:
                    db.update_user(
                        old_admin_id,
                        {
                            "status": STATUS_INACTIVE,
                            "updated_at": datetime.now(timezone.utc).isoformat(),
                        },
                    )
                    auth_service.set_enabled(old_admin["email"], False)

            now = datetime.now(timezone.utc).isoformat()
            user_id = f"USR-{uuid.uuid4().hex[:10].upper()}"
            member_id = _next_wing_admin_member_id()
            auth_service.sign_up(email=email, password=password, user_id=user_id, auto_verify=True)

            super_admins = [u for u in db.list_users() if u.get("role") == ROLE_SUPER_ADMIN]
            reports_to = super_admins[0]["user_id"] if super_admins else ""

            new_admin = {
                "user_id": user_id,
                "member_id": member_id,
                "full_name": full_name,
                "initials": compute_initials(full_name),
                "avatar_color": compute_avatar_color(user_id),
                "email": email,
                "phone": phone,
                "instagram_id": instagram_id,
                "facebook_id": facebook_id,
                "linkedin_id": linkedin_id,
                "occupation": occupation,
                "wing_id": wing_id,
                "wing_name": wing["name"],
                "role": ROLE_WING_ADMIN,
                "status": STATUS_ACTIVE,
                "email_verified": True,
                "bio": f"Wing Admin for {wing['name']} Wing, reporting to Super Admin.",
                "reports_to": reports_to,
                "created_at": now,
                "updated_at": now,
            }
            db.put_user(new_admin)
            db.update_wing(
                wing_id,
                {
                    "wing_admin_id": user_id,
                    "wing_admin_name": full_name,
                    "wing_admin_email": email,
                    "updated_at": now,
                },
            )
            log_event(
                "INFO",
                "members_lambda",
                "CREATE_WING_ADMIN",
                f"Assigned {full_name} ({member_id}) as Wing Admin for {wing['name']}",
                actor_id=actor["user_id"],
            )
            return json_response(
                201,
                {
                    "message": f"Wing Admin created and assigned to {wing['name']}.",
                    "user": serialize_user(new_admin, viewer=actor, wing_name=wing["name"]),
                },
            )

        # GET /api/members (Directory: search, filter, paginate)
        if method == "GET" and not target_id:
            q = (params.get("q") or "").strip().lower()
            wing_filter = (params.get("wing_id") or "").strip()
            role_filter = (params.get("role") or "").strip()
            status_filter = (params.get("status") or "").strip()
            page = max(1, int(params.get("page") or 1))
            page_size = min(100, max(1, int(params.get("page_size") or 12)))

            users = db.list_users()
            filtered: List[Dict[str, Any]] = []
            for u in users:
                # Non-admins only see ACTIVE members in the directory
                if actor["role"] == ROLE_MEMBER:
                    if u.get("status") != STATUS_ACTIVE:
                        continue
                elif actor["role"] == ROLE_WING_ADMIN:
                    # Wing admin sees ACTIVE users across directory, and can see non-active in their own wing
                    if u.get("status") != STATUS_ACTIVE and u.get("wing_id") != actor.get("wing_id"):
                        continue

                if wing_filter and u.get("wing_id") != wing_filter:
                    continue
                if role_filter and u.get("role") != role_filter:
                    continue
                if status_filter:
                    if u.get("status") != status_filter:
                        continue
                elif not role_filter and actor["role"] == ROLE_MEMBER:
                    pass

                if q:
                    haystack = " ".join(
                        [
                            u.get("full_name", ""),
                            u.get("occupation", ""),
                            u.get("member_id", ""),
                            u.get("phone", ""),
                            re.sub(r"\D", "", u.get("phone", "")),
                            u.get("wing_name", ""),
                            u.get("instagram_id", ""),
                            u.get("facebook_id", ""),
                        ]
                    ).lower()
                    if q not in haystack:
                        continue

                filtered.append(u)

            # Sort by role priority then member_id
            role_order = {ROLE_SUPER_ADMIN: 0, ROLE_WING_ADMIN: 1, ROLE_MEMBER: 2}
            filtered.sort(
                key=lambda u: (
                    role_order.get(u.get("role", ROLE_MEMBER), 9),
                    u.get("member_id", ""),
                )
            )
            total = len(filtered)
            total_pages = max(1, (total + page_size - 1) // page_size)
            page = min(page, total_pages)
            start = (page - 1) * page_size
            slice_items = filtered[start : start + page_size]

            return json_response(
                200,
                {
                    "items": [
                        serialize_user(u, viewer=actor, wing_name=wings.get(u.get("wing_id", ""), ""))
                        for u in slice_items
                    ],
                    "total": total,
                    "page": page,
                    "page_size": page_size,
                    "total_pages": total_pages,
                },
            )

        # Single-user routes: /api/members/{id}
        if not target_id:
            return json_response(404, {"error": f"Members route not found: {method} {path}"})

        target_user = db.get_user(target_id)
        if not target_user:
            return json_response(404, {"error": "Member not found."})

        # GET /api/members/{id}
        if method == "GET" and not action:
            if (
                actor["role"] == ROLE_MEMBER
                and target_user.get("status") != STATUS_ACTIVE
                and actor["user_id"] != target_id
            ):
                return json_response(404, {"error": "Member not found."})
            return json_response(
                200,
                {
                    "user": serialize_user(
                        target_user,
                        viewer=actor,
                        wing_name=wings.get(target_user.get("wing_id", ""), ""),
                    )
                },
            )

        # PUT /api/members/{id}
        if method == "PUT" and not action:
            is_self = actor["user_id"] == target_id
            is_super = actor["role"] == ROLE_SUPER_ADMIN
            is_wing_admin_of_target = (
                actor["role"] == ROLE_WING_ADMIN
                and actor.get("wing_id") == target_user.get("wing_id")
                and target_user.get("role") == ROLE_MEMBER
            )
            if not (is_self or is_super or is_wing_admin_of_target):
                return json_response(
                    403, {"error": "You do not have permission to edit this profile."}
                )

            updates: Dict[str, Any] = {}
            allowed_personal = [
                "full_name",
                "phone",
                "instagram_id",
                "facebook_id",
                "linkedin_id",
                "occupation",
                "bio",
            ]
            for field in allowed_personal:
                if field in body and body[field] is not None:
                    updates[field] = str(body[field]).strip()

            if "full_name" in updates:
                if len(updates["full_name"]) < 2:
                    return json_response(400, {"error": "Full name must be at least 2 characters."})
                updates["initials"] = compute_initials(updates["full_name"])

            merged_ig = updates.get("instagram_id", target_user.get("instagram_id", ""))
            merged_fb = updates.get("facebook_id", target_user.get("facebook_id", ""))
            if not merged_ig and not merged_fb:
                return json_response(
                    400, {"error": "At least one of Instagram ID or Facebook ID is required."}
                )

            if is_super and "wing_id" in body and body["wing_id"]:
                new_wing = db.get_wing(body["wing_id"])
                if not new_wing:
                    return json_response(400, {"error": "Invalid wing_id."})
                updates["wing_id"] = new_wing["wing_id"]
                updates["wing_name"] = new_wing["name"]

            updates["updated_at"] = datetime.now(timezone.utc).isoformat()
            updated = db.update_user(target_id, updates)

            # Sync wing name/email if Super Admin edited a Wing Admin
            if (
                updated
                and updated.get("role") == ROLE_WING_ADMIN
                and updated.get("wing_id")
                and "full_name" in updates
            ):
                db.update_wing(
                    updated["wing_id"],
                    {"wing_admin_name": updated["full_name"], "updated_at": updates["updated_at"]},
                )

            log_event(
                "INFO",
                "members_lambda",
                "UPDATE_PROFILE",
                f"Updated profile for {target_id}",
                actor_id=actor["user_id"],
            )
            return json_response(
                200,
                {
                    "message": "Profile updated successfully.",
                    "user": serialize_user(
                        updated or target_user,
                        viewer=actor,
                        wing_name=wings.get((updated or target_user).get("wing_id", ""), ""),
                    ),
                },
            )

        # POST /api/members/{id}/approve
        if method == "POST" and action == "approve":
            if not can_manage_wing(actor, target_user.get("wing_id", "")):
                return json_response(
                    403, {"error": "You can only approve registrations for your own wing."}
                )
            if target_user.get("status") not in {STATUS_PENDING_APPROVAL, STATUS_INACTIVE, STATUS_REJECTED}:
                return json_response(
                    400, {"error": f"User cannot be approved from status {target_user.get('status')}."}
                )
            now = datetime.now(timezone.utc).isoformat()
            updated = db.update_user(
                target_id,
                {"status": STATUS_ACTIVE, "email_verified": True, "updated_at": now},
            )
            auth_service.set_enabled(target_user["email"], True)
            # Send welcome notification
            db.put_event_item(
                {
                    "event_id": f"NOTIF-{uuid.uuid4().hex[:12].upper()}",
                    "record_type": RECORD_TYPE_NOTIFICATION,
                    "recipient_id": target_id,
                    "source_event_id": "",
                    "wing_id": target_user.get("wing_id", ""),
                    "wing_name": target_user.get("wing_name", ""),
                    "visibility": "WING_ONLY",
                    "title": "Welcome to AVLGI!",
                    "message": (
                        f"Your membership for {target_user.get('wing_name', 'your wing')} "
                        "has been approved. You can now access the member directory and events."
                    ),
                    "is_read": False,
                    "created_at": now,
                }
            )
            log_event(
                "INFO",
                "members_lambda",
                "APPROVE_MEMBER",
                f"Approved member {target_id}",
                actor_id=actor["user_id"],
            )
            return json_response(
                200,
                {
                    "message": f"{target_user['full_name']} has been approved.",
                    "user": serialize_user(updated or target_user, viewer=actor),
                },
            )

        # POST /api/members/{id}/reject
        if method == "POST" and action == "reject":
            if not can_manage_wing(actor, target_user.get("wing_id", "")):
                return json_response(
                    403, {"error": "You can only reject registrations for your own wing."}
                )
            now = datetime.now(timezone.utc).isoformat()
            updated = db.update_user(
                target_id, {"status": STATUS_REJECTED, "updated_at": now}
            )
            auth_service.set_enabled(target_user["email"], False)
            log_event(
                "INFO",
                "members_lambda",
                "REJECT_MEMBER",
                f"Rejected member {target_id}",
                actor_id=actor["user_id"],
            )
            return json_response(
                200,
                {
                    "message": f"Registration for {target_user['full_name']} was rejected.",
                    "user": serialize_user(updated or target_user, viewer=actor),
                },
            )

        # PATCH /api/members/{id}/status
        if method in {"PATCH", "POST"} and action == "status":
            new_status = (body.get("status") or "").strip().upper()
            if new_status not in {STATUS_ACTIVE, STATUS_INACTIVE}:
                return json_response(400, {"error": "Status must be ACTIVE or INACTIVE."})

            if target_user.get("role") == ROLE_SUPER_ADMIN:
                return json_response(403, {"error": "Cannot deactivate Super Admin account."})

            if target_user.get("role") == ROLE_WING_ADMIN:
                if actor["role"] != ROLE_SUPER_ADMIN:
                    return json_response(
                        403, {"error": "Only Super Admin can change Wing Admin account status."}
                    )
            else:
                if not can_manage_wing(actor, target_user.get("wing_id", "")):
                    return json_response(
                        403, {"error": "You can only manage members in your assigned wing."}
                    )

            now = datetime.now(timezone.utc).isoformat()
            updated = db.update_user(target_id, {"status": new_status, "updated_at": now})
            auth_service.set_enabled(target_user["email"], new_status == STATUS_ACTIVE)
            log_event(
                "INFO",
                "members_lambda",
                "UPDATE_STATUS",
                f"Set user {target_id} status to {new_status}",
                actor_id=actor["user_id"],
            )
            return json_response(
                200,
                {
                    "message": f"Account status updated to {new_status}.",
                    "user": serialize_user(updated or target_user, viewer=actor),
                },
            )

        return json_response(404, {"error": f"Members route not found: {method} {path}"})
    except Exception as exc:
        log_event("ERROR", "members_lambda", "UNHANDLED_ERROR", str(exc), actor_id=actor.get("user_id"))
        return json_response(500, {"error": "Internal members service error."})
